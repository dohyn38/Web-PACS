import numpy as np
import pytest

from core import roles, workflow
from core.workflow import WorkflowError
from services import guard, review
from services.files import LocalFileStore
from services.guard import AuthError, PermissionDenied, make_user
from services.review import SaveFailed, ValidationError
from services.store import MemoryStore


@pytest.fixture
def env(tmp_path):
    store = MemoryStore()
    store.create("users", "reg1", {"role": roles.REGISTRAR})
    store.create("users", "rev1", {"role": roles.REVIEWER})
    store.create("users", "rev2", {"role": roles.REVIEWER})
    store.create("users", "adm1", {"role": roles.ADMIN})
    return {
        "store": store, "files": LocalFileStore(tmp_path / "res"),
        "reg": make_user("reg1", "r@x", roles.REGISTRAR),
        "rev": make_user("rev1", "v@x", roles.REVIEWER),
        "rev2": make_user("rev2", "v2@x", roles.REVIEWER),
        "adm": make_user("adm1", "a@x", roles.ADMIN),
    }


def _case_in_review(env, case_id="C1"):
    s = env["store"]
    review.create_case(env["reg"], s, case_id, "Chest X-ray")
    review.register_image_record(env["reg"], s, case_id, "img1", "a.dcm",
                                 "DICOM", 100, "orig/img1.dcm")
    review.assign_case(env["adm"], s, case_id, "rev1")
    review.change_status(env["rev"], s, case_id, workflow.IN_REVIEW)


# ------------------------------------------------ 권한
def test_anonymous_rejected(env):
    with pytest.raises(AuthError):
        review.create_case(None, env["store"], "C1", "CXR")
    with pytest.raises(AuthError):
        review.list_cases({}, env["store"])


def test_forged_permissions_ignored(env):
    fake = dict(env["reg"], permissions=[roles.CASE_ASSIGN])
    review.create_case(env["reg"], env["store"], "C1", "CXR")
    with pytest.raises(PermissionDenied):
        review.assign_case(fake, env["store"], "C1", "rev1")


def test_registrar_cannot_assign_or_review(env):
    s = env["store"]
    review.create_case(env["reg"], s, "C1", "CXR")
    with pytest.raises(PermissionDenied):
        review.assign_case(env["reg"], s, "C1", "rev1")
    with pytest.raises(PermissionDenied):
        review.add_memo(env["reg"], s, "C1", "hi")


def test_reviewer_cannot_create_case(env):
    with pytest.raises(PermissionDenied):
        review.create_case(env["rev"], env["store"], "C1", "CXR")


def test_unknown_role_has_no_permission():
    assert not guard.can(make_user("u", "e", "hacker"), roles.CASE_READ)


def test_scope_filtering(env):
    s = env["store"]
    review.create_case(env["reg"], s, "C1", "CXR")
    review.create_case(env["reg"], s, "C2", "CXR")
    review.assign_case(env["adm"], s, "C1", "rev1")
    assert len(review.list_cases(env["adm"], s)) == 2
    assert [c["case_id"] for c in review.list_cases(env["rev"], s)] == ["C1"]
    assert review.list_cases(env["rev2"], s) == []
    with pytest.raises(PermissionDenied):
        review.get_case(env["rev2"], s, "C1")


# ------------------------------------------------ 상태 규칙
def test_full_flow(env):
    s = env["store"]
    _case_in_review(env)
    review.save_report(env["rev"], s, "C1", "요약")
    c = review.change_status(env["rev"], s, "C1", workflow.COMPLETED)
    assert c["status"] == workflow.COMPLETED
    todo, done = review.split_tasks(review.list_cases(env["adm"], s))
    assert todo == [] and len(done) == 1


def test_invalid_transitions(env):
    s = env["store"]
    review.create_case(env["reg"], s, "C1", "CXR")
    with pytest.raises(WorkflowError):
        review.change_status(env["adm"], s, "C1", workflow.COMPLETED)
    review.assign_case(env["adm"], s, "C1", "rev1")
    with pytest.raises(PermissionDenied):  # 담당 아닌 검토자는 접근 범위 밖
        review.change_status(env["rev2"], s, "C1", workflow.IN_REVIEW)


def test_complete_requires_report(env):
    _case_in_review(env)
    with pytest.raises(WorkflowError):
        review.change_status(env["rev"], env["store"], "C1", workflow.COMPLETED)


def test_reopen_needs_admin_and_reason_and_is_logged(env):
    s = env["store"]
    _case_in_review(env)
    review.save_report(env["rev"], s, "C1", "요약")
    review.change_status(env["rev"], s, "C1", workflow.COMPLETED)
    with pytest.raises(WorkflowError):
        review.change_status(env["rev"], s, "C1", workflow.IN_REVIEW, "x")
    with pytest.raises(WorkflowError):
        review.change_status(env["adm"], s, "C1", workflow.IN_REVIEW, "  ")
    review.change_status(env["adm"], s, "C1", workflow.IN_REVIEW, "보완 필요")
    last = review.get_case_history(env["adm"], s, "C1")[-1]
    assert last["detail"]["reason"] == "보완 필요"


def test_actions_blocked_by_state(env):
    s = env["store"]
    review.create_case(env["reg"], s, "C1", "CXR")
    review.assign_case(env["adm"], s, "C1", "rev1")
    with pytest.raises(WorkflowError):  # 배정 상태에서는 메모 불가
        review.add_memo(env["rev"], s, "C1", "memo")


def test_assign_only_to_reviewer_and_reassign(env):
    s = env["store"]
    review.create_case(env["reg"], s, "C1", "CXR")
    with pytest.raises(ValidationError):
        review.assign_case(env["adm"], s, "C1", "reg1")
    review.assign_case(env["adm"], s, "C1", "rev1")
    review.assign_case(env["adm"], s, "C1", "rev2")
    assert review.get_case(env["adm"], s, "C1")["assignee"] == "rev2"


def test_duplicate_case_and_image_blocked(env):
    s = env["store"]
    review.create_case(env["reg"], s, "C1", "CXR")
    with pytest.raises(ValidationError):
        review.create_case(env["reg"], s, "C1", "CXR")
    review.register_image_record(env["reg"], s, "C1", "i", "a", "PNG", 1, "p")
    with pytest.raises(ValidationError):
        review.register_image_record(env["reg"], s, "C1", "i", "b", "PNG", 1, "q")


def test_case_filters(env):
    s = env["store"]
    review.create_case(env["reg"], s, "PNEU-001", "Chest X-ray")
    review.create_case(env["reg"], s, "MG-002", "Mammography")
    assert len(review.list_cases(env["adm"], s, text="chest")) == 1
    assert len(review.list_cases(env["adm"], s, status=workflow.ASSIGNED)) == 0


# ------------------------------------------------ 처리 결과·기록
ARGS = dict(image_id="img1", algorithm="clahe", params={"clip": 2.0},
            roi={"x": 1, "y": 2, "w": 3, "h": 4}, stats={"mean": 1.5})


def test_save_result_and_query_by_image(env):
    s = env["store"]
    _case_in_review(env)
    out = review.save_processing_result(
        env["rev"], s, env["files"], result_image=np.zeros((4, 4)), **ARGS)
    assert not out["duplicate"]
    assert env["files"].exists(out["result"]["result_ref"])
    h = review.get_image_history(env["rev"], s, "img1")
    assert h["results"][0]["params"] == {"clip": 2.0}
    assert h["results"][0]["created_by"] == "rev1"


def test_duplicate_result_not_recorded_twice(env):
    s = env["store"]
    _case_in_review(env)
    a = review.save_processing_result(env["rev"], s, env["files"],
                                      result_image=np.zeros((2, 2)), **ARGS)
    b = review.save_processing_result(env["rev"], s, env["files"],
                                      result_image=np.zeros((2, 2)), **ARGS)
    assert b["duplicate"] and a["result"]["result_id"] == b["result"]["result_id"]
    assert len(s.query("results")) == 1


def test_different_params_make_new_result(env):
    s = env["store"]
    _case_in_review(env)
    review.save_processing_result(env["rev"], s, env["files"],
                                  result_image=np.zeros((2, 2)), **ARGS)
    other = dict(ARGS, params={"clip": 3.0})
    out = review.save_processing_result(env["rev"], s, env["files"],
                                        result_image=np.zeros((2, 2)), **other)
    assert not out["duplicate"] and len(s.query("results")) == 2


def test_db_failure_removes_orphan_file(env):
    s = env["store"]
    _case_in_review(env)

    class Broken(MemoryStore):
        def create(self, col, doc_id, data):
            if col == "results":
                raise RuntimeError("db down")
            super().create(col, doc_id, data)

    broken = Broken()
    broken._data = s._data
    with pytest.raises(SaveFailed):
        review.save_processing_result(env["rev"], broken, env["files"],
                                      result_image=np.zeros((2, 2)), **ARGS)
    rid = review.result_key("img1", "clahe", {"clip": 2.0}, ARGS["roi"])
    assert not env["files"].exists(f"C1/img1/{rid}.npy")
    assert s.query("results") == []


def test_file_failure_creates_no_record(env):
    s = env["store"]
    _case_in_review(env)

    class BadFiles(LocalFileStore):
        def save_array(self, rel_path, image):
            raise OSError("disk full")

    with pytest.raises(SaveFailed):
        review.save_processing_result(env["rev"], s, BadFiles(),
                                      result_image=np.zeros((2, 2)), **ARGS)
    assert s.query("results") == []


def test_other_reviewer_cannot_save_or_read(env):
    s = env["store"]
    _case_in_review(env)
    with pytest.raises(PermissionDenied):
        review.save_processing_result(env["rev2"], s, env["files"],
                                      result_image=np.zeros((2, 2)), **ARGS)
    with pytest.raises(PermissionDenied):
        review.get_image_history(env["rev2"], s, "img1")


# ------------------------------------------------ 메모·리포트
def test_memo_idempotent_and_revisions(env):
    s = env["store"]
    _case_in_review(env)
    m1 = review.add_memo(env["rev"], s, "C1", "첫 메모", "img1", request_id="r1")
    m2 = review.add_memo(env["rev"], s, "C1", "첫 메모", "img1", request_id="r1")
    assert m1["id"] == m2["id"] and len(s.query("memos")) == 1
    m3 = review.edit_memo(env["rev"], s, m1["id"], "수정본")
    assert m3["revisions"][0]["text"] == "첫 메모"
    assert review.get_image_history(env["rev"], s, "img1")["memos"][0]["text"] == "수정본"


def test_memo_validation_and_author_only(env):
    s = env["store"]
    _case_in_review(env)
    with pytest.raises(ValidationError):
        review.add_memo(env["rev"], s, "C1", "   ")
    m = review.add_memo(env["rev"], s, "C1", "x")
    with pytest.raises(PermissionDenied):
        review.edit_memo(env["rev2"], s, m["id"], "hack")


def test_report_has_disclaimer(env):
    _case_in_review(env)
    r = review.save_report(env["rev"], env["store"], "C1", "요약")
    assert "교육용" in r["disclaimer"]
    with pytest.raises(ValidationError):
        review.save_report(env["rev"], env["store"], "C1", "")


# ------------------------------------------------ A 연동용 추가 API
def test_create_many_is_atomic():
    from services.store import AlreadyExists
    s = MemoryStore()
    s.create("cases", "c1", {"a": 1})
    with pytest.raises(AlreadyExists):
        s.create_many([("images", "i1", {}), ("cases", "c1", {"a": 2})])
    assert s.get("images", "i1") is None and s.get("cases", "c1") == {"a": 1}
    s.create_many([("images", "i1", {}), ("cases", "c2", {})])
    assert s.get("images", "i1") is not None and s.get("cases", "c2") is not None


def test_list_case_memos_scope_and_order(env):
    s = env["store"]
    _case_in_review(env)
    review.add_memo(env["rev"], s, "C1", "첫째", now="2026-01-01T00:00:00")
    review.add_memo(env["rev"], s, "C1", "둘째", now="2026-01-02T00:00:00")
    memos = review.list_case_memos(env["adm"], s, "C1")
    assert [m["text"] for m in memos] == ["첫째", "둘째"]
    with pytest.raises(PermissionDenied):
        review.list_case_memos(env["rev2"], s, "C1")
    with pytest.raises(AuthError):
        review.list_case_memos(None, s, "C1")
