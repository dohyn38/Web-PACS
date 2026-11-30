"""Firebase Authentication 로그인/로그아웃과 역할 조회. 담당: C.

- 로그인: Firebase Auth REST API(signInWithPassword)로 ID 토큰을 받는다.
- 서버 검증: firebase-admin verify_id_token으로 토큰을 확인해 uid를 얻는다.
- 역할: Firestore users/{uid}.role 에서 읽는다 (클라이언트 값 신뢰 금지).
키/서비스 계정은 .streamlit/secrets.toml 또는 환경변수로만 주입한다 (저장소 금지).
"""
import json
import os
import urllib.error
import urllib.request

from services import guard

SIGN_IN_URL = ("https://identitytoolkit.googleapis.com/v1/"
               "accounts:signInWithPassword?key={key}")


class LoginFailed(Exception):
    pass


def init_firebase(service_account_info: dict):
    """firebase-admin 초기화(1회). service_account_info는 secrets에서 읽은 dict."""
    import firebase_admin
    from firebase_admin import credentials, firestore
    if not firebase_admin._apps:
        firebase_admin.initialize_app(credentials.Certificate(service_account_info))
    return firestore.client()


def sign_in(email: str, password: str, api_key: str | None = None) -> dict:
    """이메일/비밀번호 로그인. 성공 시 {'id_token','uid','email'} 반환."""
    api_key = api_key or os.environ.get("FIREBASE_WEB_API_KEY", "")
    if not email or not password:
        raise LoginFailed("이메일과 비밀번호를 입력하세요.")
    if not api_key:
        raise LoginFailed("Firebase API 키가 설정되지 않았습니다.")
    body = json.dumps({"email": email, "password": password,
                       "returnSecureToken": True}).encode()
    req = urllib.request.Request(
        SIGN_IN_URL.format(key=api_key), data=body,
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.load(r)
    except urllib.error.HTTPError:
        raise LoginFailed("이메일 또는 비밀번호가 올바르지 않습니다.") from None
    except urllib.error.URLError:
        raise LoginFailed("로그인 서버에 연결할 수 없습니다.") from None
    return {"id_token": data["idToken"], "uid": data["localId"],
            "email": data["email"]}


def verify_token(id_token: str) -> dict:
    """ID 토큰 검증 → {'uid','email'}. 실패 시 AuthError."""
    from firebase_admin import auth as fb_auth
    try:
        # 로컬/서버 간 수 초의 시계 오차(Token used too early) 허용
        decoded = fb_auth.verify_id_token(id_token, clock_skew_seconds=10)
    except Exception as e:  # 만료/위조 등
        raise guard.AuthError("유효하지 않은 로그인 정보입니다.") from e
    return {"uid": decoded["uid"], "email": decoded.get("email", "")}


def load_user(store, uid: str, email: str = "") -> dict:
    """users/{uid} 에서 역할을 읽어 A에게 줄 사용자 컨텍스트를 만든다.

    등록되지 않은 계정은 접근 불가(AuthError).
    """
    doc = store.get("users", uid)
    if not doc or doc.get("role") not in ("registrar", "reviewer", "admin"):
        raise guard.AuthError("권한이 등록되지 않은 계정입니다. 관리자에게 문의하세요.")
    return guard.make_user(uid, email or doc.get("email", ""), doc["role"])


def login(store, email: str, password: str, api_key: str | None = None) -> dict:
    """로그인 → 토큰 검증 → 역할 로드. A는 이 함수만 호출하면 된다.

    반환: user dict (+ 'id_token'). 세션(st.session_state)에 저장한다.
    """
    s = sign_in(email, password, api_key)
    info = verify_token(s["id_token"])
    user = load_user(store, info["uid"], info["email"])
    user["id_token"] = s["id_token"]
    return user


def revalidate(store, user: dict) -> dict:
    """매 요청마다 호출 가능: 토큰 재검증 + 역할 재조회(역할 변경/만료 반영)."""
    if not user or not user.get("id_token"):
        raise guard.AuthError("로그인이 필요합니다.")
    info = verify_token(user["id_token"])
    fresh = load_user(store, info["uid"], info["email"])
    fresh["id_token"] = user["id_token"]
    return fresh
