"""검토 업무 상태 전이 규칙. 담당: C.

접수 → 배정 → 검토 중 → 완료, 완료 후 재개(관리 담당자, 사유 필수).
순수 함수라 Firebase 없이 테스트할 수 있다.
"""
from core import roles

RECEIVED = "received"      # 접수
ASSIGNED = "assigned"      # 배정
IN_REVIEW = "in_review"    # 검토 중
COMPLETED = "completed"    # 완료

STATUS_LABELS = {
    RECEIVED: "접수", ASSIGNED: "배정", IN_REVIEW: "검토 중", COMPLETED: "완료",
}
ACTIVE_STATUSES = (RECEIVED, ASSIGNED, IN_REVIEW)  # 처리할 업무
DONE_STATUSES = (COMPLETED,)                        # 완료된 업무

# (현재, 다음) -> (필요 권한, 담당 검토자 본인만 가능 여부, 사유 필수 여부)
TRANSITIONS = {
    (RECEIVED, ASSIGNED): (roles.CASE_ASSIGN, False, False),
    (ASSIGNED, IN_REVIEW): (roles.REVIEW_START, True, False),
    (IN_REVIEW, COMPLETED): (roles.REVIEW_COMPLETE, True, False),
    (COMPLETED, IN_REVIEW): (roles.CASE_REOPEN, False, True),  # 재검토
}

# 상태별 허용 동작 (케이스 수준)
STATE_ACTIONS = {
    RECEIVED: frozenset({"assign"}),
    ASSIGNED: frozenset({"assign", "start_review"}),  # 재배정 허용
    IN_REVIEW: frozenset({"save_result", "write_memo", "write_report", "complete"}),
    COMPLETED: frozenset({"reopen"}),
}


class WorkflowError(Exception):
    """허용되지 않은 상태 변경/동작."""


def next_statuses(current: str) -> list:
    return [b for (a, b) in TRANSITIONS if a == current]


def action_allowed(status: str, action: str) -> bool:
    return action in STATE_ACTIONS.get(status, frozenset())


def check_transition(current, target, *, role, uid, assignee, reason="",
                     has_report=True):
    """전이가 허용되면 None, 아니면 WorkflowError."""
    rule = TRANSITIONS.get((current, target))
    if rule is None:
        raise WorkflowError(
            f"'{STATUS_LABELS.get(current, current)}' 상태에서 "
            f"'{STATUS_LABELS.get(target, target)}'(으)로 변경할 수 없습니다.")
    perm, assignee_only, need_reason = rule
    if perm not in roles.permissions_for(role):
        raise WorkflowError("이 상태 변경을 실행할 권한이 없습니다.")
    if assignee_only and assignee != uid:
        raise WorkflowError("담당자로 배정된 검토자만 실행할 수 있습니다.")
    if need_reason and not (reason or "").strip():
        raise WorkflowError("사유를 입력해야 합니다.")
    if target == COMPLETED and not has_report:
        raise WorkflowError("요약 리포트를 작성해야 완료할 수 있습니다.")
