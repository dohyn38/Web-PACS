"""교육용 PACS — C 영역(로그인·권한·검토 업무·기록) 확인용 화면.

secrets.toml에 Firebase 설정이 있으면 실제 Firebase/Firestore를 쓰고,
없으면 '데모 모드'(메모리 저장소, 앱 재시작 시 초기화)로 동작한다.
A가 만드는 전체 화면은 이 파일의 로그인/세션 구조를 그대로 가져다 쓰면 된다.
"""
import uuid

import streamlit as st

from core import roles, workflow
from core.workflow import WorkflowError
from services import auth, guard, review
from services.files import LocalFileStore
from services.guard import AuthError, PermissionDenied
from services.review import SaveFailed, ValidationError
from services.store import FirestoreStore, MemoryStore

st.set_page_config(page_title="교육용 PACS", layout="wide")
EXPECTED = (AuthError, PermissionDenied, WorkflowError, ValidationError, SaveFailed)

DEMO_ACCOUNTS = {
    "reg1": ("registrar", "등록 담당자 (demo)"),
    "rev1": ("reviewer", "검토 담당자 1 (demo)"),
    "rev2": ("reviewer", "검토 담당자 2 (demo)"),
    "adm1": ("admin", "관리 담당자 (demo)"),
}


@st.cache_resource
def get_runtime():
    try:
        sa = dict(st.secrets["firebase_service_account"])
        api_key = st.secrets["firebase_web_api_key"]
    except Exception:
        sa = api_key = None
    if sa:
        return {"demo": False, "store": FirestoreStore(auth.init_firebase(sa)),
                "api_key": api_key, "files": LocalFileStore("data/results")}
    store = MemoryStore()
    for uid, (role, _) in DEMO_ACCOUNTS.items():
        store.create("users", uid, {"role": role, "email": f"{uid}@demo"})
    reg = guard.make_user("reg1", "reg1@demo", roles.REGISTRAR)
    adm = guard.make_user("adm1", "adm1@demo", roles.ADMIN)
    review.create_case(reg, store, "PNEU-001", "Chest X-ray (RSNA 모의)")
    review.create_case(reg, store, "PNEU-002", "Chest X-ray (RSNA 모의)")
    review.assign_case(adm, store, "PNEU-002", "rev1")
    return {"demo": True, "store": store, "api_key": None,
            "files": LocalFileStore("data/results")}


rt = get_runtime()
store = rt["store"]


def guarded(fn, *args, success=None, **kwargs):
    """서비스 호출 + 예상 가능한 오류는 화면에 안내."""
    try:
        out = fn(*args, **kwargs)
        if success:
            st.success(success)
        return out
    except EXPECTED as e:
        st.error(str(e))
    except Exception as e:  # 예기치 못한 오류
        st.error(f"처리 중 오류가 발생했습니다: {e}")
    return None


# ------------------------------------------------------------------ 로그인
def login_view():
    st.title("교육용 PACS")
    st.caption("교육용 모의 케이스 — 실제 환자 정보·진단 목적이 아닙니다.")
    if rt["demo"]:
        st.warning("데모 모드: Firebase 설정이 없어 메모리 저장소를 사용 중입니다.")
        uid = st.selectbox("데모 계정", list(DEMO_ACCOUNTS),
                           format_func=lambda u: DEMO_ACCOUNTS[u][1])
        if st.button("로그인", type="primary"):
            st.session_state["user"] = guard.make_user(
                uid, f"{uid}@demo", DEMO_ACCOUNTS[uid][0])
            st.rerun()
        return
    with st.form("login"):
        email = st.text_input("이메일")
        pw = st.text_input("비밀번호", type="password")
        if st.form_submit_button("로그인", type="primary"):
            user = guarded(auth.login, store, email, pw, rt["api_key"])
            if user:
                st.session_state["user"] = user
                st.rerun()


user = st.session_state.get("user")
if not user:
    login_view()
    st.stop()

# 실제 모드: 매 실행마다 토큰·역할 재검증 (역할 변경/만료 반영)
if not rt["demo"]:
    try:
        user = auth.revalidate(store, user)
        st.session_state["user"] = user
    except EXPECTED as e:
        st.session_state.pop("user", None)
        st.error(str(e))
        st.stop()

with st.sidebar:
    st.subheader("로그인 정보")
    st.write(f"**{user['email']}**")
    st.write(f"역할: {roles.ROLE_LABELS[user['role']]}")
    with st.expander("내 권한"):
        st.write(user["permissions"])
    if st.button("로그아웃"):
        st.session_state.pop("user", None)
        st.rerun()

st.title("교육용 PACS · 검토 업무")
tab_list, tab_new, tab_detail = st.tabs(["케이스 목록", "케이스 등록", "케이스 상세"])

# ------------------------------------------------------------------ 목록
with tab_list:
    c1, c2 = st.columns(2)
    text = c1.text_input("검색 (케이스 ID / 검사 구분)")
    status = c2.selectbox("상태", [""] + list(workflow.STATUS_LABELS),
                          format_func=lambda s: workflow.STATUS_LABELS.get(s, "전체"))
    cases = guarded(review.list_cases, user, store, status or None, text or None) or []
    todo, done = review.split_tasks(cases)

    def show(rows):
        if not rows:
            st.info("해당하는 케이스가 없습니다.")
            return
        st.dataframe([{
            "케이스 ID": c["case_id"], "검사": c["exam_type"],
            "상태": workflow.STATUS_LABELS[c["status"]],
            "담당자": c["assignee"] or "-", "등록일": c["registered_at"][:16],
        } for c in rows], width="stretch", hide_index=True)

    st.markdown(f"#### 처리할 업무 ({len(todo)})")
    show(todo)
    st.markdown(f"#### 완료된 업무 ({len(done)})")
    show(done)

# ------------------------------------------------------------------ 등록
with tab_new:
    if not guard.can(user, roles.CASE_CREATE):
        st.info("케이스 등록 권한이 없는 역할입니다.")
    else:
        with st.form("new_case", clear_on_submit=True):
            new_id = st.text_input("케이스 ID (모의)")
            exam = st.text_input("검사 구분", value="Chest X-ray")
            if st.form_submit_button("등록"):
                guarded(review.create_case, user, store, new_id, exam,
                        success="케이스를 등록했습니다. 목록을 새로고침하려면 아무 버튼이나 누르세요.")

# ------------------------------------------------------------------ 상세
with tab_detail:
    ids = [c["case_id"] for c in cases]
    if not ids:
        st.info("접근 가능한 케이스가 없습니다.")
        st.stop()
    cid = st.selectbox("케이스 선택", ids)
    case = guarded(review.get_case, user, store, cid)
    if case:
        st.write(f"**상태:** {workflow.STATUS_LABELS[case['status']]} · "
                 f"**담당자:** {case['assignee'] or '-'}")

        # 담당자 배정 (관리 담당)
        if guard.can(user, roles.CASE_ASSIGN) and workflow.action_allowed(
                case["status"], "assign"):
            reviewers = [d["id"] for d in store.query("users", role=roles.REVIEWER)]
            who = st.selectbox("검토 담당자", reviewers, key="assignee")
            if st.button("배정"):
                if guarded(review.assign_case, user, store, cid, who,
                           success="배정했습니다."):
                    st.rerun()

        # 상태 변경 버튼: 허용 전이만 표시 (접수→배정은 '배정' 버튼으로)
        for target in workflow.next_statuses(case["status"]):
            if case["status"] == workflow.RECEIVED:
                continue
            reason = ""
            if case["status"] == workflow.COMPLETED:
                reason = st.text_input("재검토 사유", key="reason")
            if st.button(f"→ {workflow.STATUS_LABELS[target]}", key=f"to_{target}"):
                if guarded(review.change_status, user, store, cid, target, reason,
                           success="상태를 변경했습니다."):
                    st.rerun()

        # 메모·리포트 (검토 중 + 담당 검토자만 서버가 허용)
        if guard.can(user, roles.MEMO_WRITE):
            st.markdown("##### 메모 / 리포트")
            if "memo_req" not in st.session_state:
                st.session_state["memo_req"] = uuid.uuid4().hex
            memo = st.text_area("검토 메모", key="memo_text")
            if st.button("메모 저장"):
                if guarded(review.add_memo, user, store, cid, memo,
                           request_id=st.session_state["memo_req"],
                           success="메모를 저장했습니다."):
                    st.session_state["memo_req"] = uuid.uuid4().hex
            summary = st.text_area("요약 리포트", key="report_text")
            if st.button("리포트 저장"):
                guarded(review.save_report, user, store, cid, summary,
                        success="리포트를 저장했습니다.")

        if case.get("report"):
            st.info(f"리포트: {case['report']['summary']}\n\n"
                    f"({case['report']['disclaimer']})")

        st.markdown("##### 변경 이력")
        hist = guarded(review.get_case_history, user, store, cid) or []
        st.dataframe([{"시간": h["at"][:19], "작업": h["action"], "작성자": h["by"],
                       "상세": str(h["detail"])} for h in hist],
                     width="stretch", hide_index=True)
