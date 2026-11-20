# C 모듈 인터페이스 (A·B 공유용)

모든 서비스 함수: `fn(user, store, ...)`. `user`는 로그인 시 받은 dict, `store`는 앱 시작 시 1회 만든 저장소.
예외: `AuthError`(비로그인) · `PermissionDenied`(권한/범위) · `WorkflowError`(상태 규칙) · `ValidationError`(입력) · `SaveFailed`(저장 실패) — 모두 `st.error(str(e))`로 표시.

## 초기화 (A, 앱 시작)
```python
from services import auth, store as st_store
from services.files import LocalFileStore
db = auth.init_firebase(dict(st.secrets["firebase_service_account"]))
store = st_store.FirestoreStore(db)
files = LocalFileStore("data/results")        # JCloud 영구 디스크 경로
user = auth.login(store, email, password, st.secrets["firebase_web_api_key"])
st.session_state["user"] = user               # 로그아웃: 세션에서 삭제
```

## user dict
`{"uid", "email", "role": registrar|reviewer|admin, "permissions": [...], "id_token"}`
화면 버튼 표시: `guard.can(user, roles.CASE_ASSIGN)`. (서버는 role로 다시 검사하므로 표시용일 뿐)

## 함수 (services/review.py)
| 함수 | 인자 | 반환 |
|---|---|---|
| `create_case` | case_id, exam_type | case dict |
| `list_cases` | status=None, text=None | list[case] (접근 범위만) |
| `split_tasks` | cases | (처리할 업무, 완료 업무) |
| `get_case` | case_id | case |
| `assign_case` | case_id, assignee_uid | case |
| `change_status` | case_id, target, reason="" | case |
| `register_image_record` | case_id, image_id, filename, fmt, size_bytes, file_ref | image dict |
| `list_images` | case_id | list[image] |
| `save_processing_result` | **files**, image_id, algorithm, params, roi, stats, result_image(np.ndarray) | `{"result", "duplicate"}` |
| `add_memo` | case_id, text, image_id=None, result_id=None, request_id=None | memo |
| `edit_memo` | memo_id, new_text | memo |
| `save_report` | case_id, summary | report |
| `get_image_history` | image_id | `{"image","results","memos","history"}` |
| `get_case_history` | case_id | list[history] |

### B → C 전달 형식 (save_processing_result)
- `algorithm`: str (예: `"clahe"`), `params`: dict (JSON 직렬화 가능)
- `roi`: `{"x","y","w","h"}` (원본 영상 기준 정수 좌표) 또는 None
- `stats`: `{"mean","var",...}` (히스토그램은 list)
- `request_id`: 화면에서 폼 열 때 `uuid4().hex` 1회 생성 → 연속 클릭 중복 방지

## 상태 전이
| 전이 | 실행 주체 | 조건 |
|---|---|---|
| 접수 → 배정 | admin | 검토자 지정 |
| 배정 → 검토 중 | 담당 reviewer | 본인 배정 |
| 검토 중 → 완료 | 담당 reviewer | 리포트 작성됨 |
| 완료 → 검토 중(재검토) | admin | 사유 필수, 이력 기록 |

## Firestore 컬렉션
`users/{uid}`(role) · `cases/{case_id}` · `images/{image_id}` · `results/{result_id}` · `memos/{id}` · `history/{auto}`

## secrets (저장소에 올리지 말 것) — `.streamlit/secrets.toml`
```toml
firebase_web_api_key = "..."
[firebase_service_account]   # 서비스 계정 JSON 필드를 그대로
type = "service_account"
...
```
Firestore 보안 규칙은 클라이언트 직접 접근 전체 차단(`allow read, write: if false;`) — 서버(Admin SDK)만 접근.
