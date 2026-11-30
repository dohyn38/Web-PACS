"""역할(Role)과 권한(Permission) 정의. 담당: C.

화면 표시용 권한(A가 사용)과 서버 측 권한 검사(services/guard.py)가
같은 표를 쓰도록 한 곳에서 관리한다.
"""

REGISTRAR = "registrar"  # 등록 담당자
REVIEWER = "reviewer"    # 검토 담당자
ADMIN = "admin"          # 관리 담당자

ROLES = (REGISTRAR, REVIEWER, ADMIN)

ROLE_LABELS = {REGISTRAR: "등록 담당자", REVIEWER: "검토 담당자", ADMIN: "관리 담당자"}

# 권한 이름
CASE_READ = "case:read"
CASE_CREATE = "case:create"
IMAGE_REGISTER = "image:register"
CASE_ASSIGN = "case:assign"
REVIEW_START = "review:start"
REVIEW_COMPLETE = "review:complete"
CASE_REOPEN = "case:reopen"
RESULT_SAVE = "result:save"
MEMO_WRITE = "memo:write"
REPORT_WRITE = "report:write"
HISTORY_READ = "history:read"

ROLE_PERMISSIONS = {
    REGISTRAR: frozenset({CASE_READ, CASE_CREATE, IMAGE_REGISTER, HISTORY_READ}),
    REVIEWER: frozenset({
        CASE_READ, REVIEW_START, REVIEW_COMPLETE, RESULT_SAVE,
        MEMO_WRITE, REPORT_WRITE, HISTORY_READ,
    }),
    ADMIN: frozenset({
        CASE_READ, CASE_CREATE, IMAGE_REGISTER, CASE_ASSIGN, CASE_REOPEN,
        HISTORY_READ,
    }),
}


def permissions_for(role: str) -> frozenset:
    """알 수 없는 역할은 권한 없음(빈 집합)."""
    return ROLE_PERMISSIONS.get(role, frozenset())
