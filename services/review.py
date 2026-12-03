"""케이스·검토 업무·기록 서비스. 담당: C.

모든 공개 함수는 첫 인자로 user(로그인 컨텍스트), 둘째로 store를 받고,
실행 전에 권한(guard.require) → 접근 범위 → 상태 규칙 순으로 검사한다.
Firestore 컬렉션: users, cases, images, results, memos, history
"""
import hashlib
import json
from datetime import datetime, timezone

from core import roles, workflow
from core.workflow import WorkflowError
from services import guard
from services.store import AlreadyExists


class ValidationError(Exception):
    pass


class SaveFailed(Exception):
    pass


def _now(now=None):
    return now or datetime.now(timezone.utc).isoformat()


def _log(store, user, case_id, action, image_id=None, detail=None, now=None):
    store.add("history", {
        "case_id": case_id, "image_id": image_id, "action": action,
        "by": user["uid"], "at": _now(now), "detail": detail or {},
    })


def _load_case(store, case_id):
    case = store.get("cases", case_id)
    if case is None:
        raise ValidationError(f"케이스 '{case_id}'를 찾을 수 없습니다.")
    return case


def _check_scope(user, case):
    """역할별 접근 범위: admin 전체, reviewer 배정된 케이스, registrar 본인 등록."""
    role = user["role"]
    if role == roles.ADMIN:
        return
    if role == roles.REVIEWER and case.get("assignee") == user["uid"]:
        return
    if role == roles.REGISTRAR and case.get("created_by") == user["uid"]:
        return
    raise guard.PermissionDenied("이 케이스에 접근할 수 없습니다.")


def _check_action(user, case, action):
    if not workflow.action_allowed(case["status"], action):
        raise WorkflowError(
            f"'{workflow.STATUS_LABELS[case['status']]}' 상태에서는 "
            f"이 작업을 할 수 없습니다.")
    if user["role"] == roles.REVIEWER and case.get("assignee") != user["uid"]:
        raise guard.PermissionDenied("담당자로 배정된 검토자만 실행할 수 있습니다.")


# ---------------------------------------------------------------- 케이스
def create_case(user, store, case_id, exam_type, now=None):
    guard.require(user, roles.CASE_CREATE)
    case_id, exam_type = (case_id or "").strip(), (exam_type or "").strip()
    if not case_id or not exam_type:
        raise ValidationError("케이스 ID와 검사 구분을 입력하세요.")
    case = {
        "case_id": case_id, "exam_type": exam_type, "mock": True,
        "registered_at": _now(now), "created_by": user["uid"],
        "assignee": None, "status": workflow.RECEIVED, "report": None,
    }
    try:
        store.create("cases", case_id, case)
    except AlreadyExists:
        raise ValidationError(f"이미 존재하는 케이스 ID입니다: {case_id}") from None
    _log(store, user, case_id, "case_created", now=now)
    return case


def get_case(user, store, case_id):
    guard.require(user, roles.CASE_READ)
    case = _load_case(store, case_id)
    _check_scope(user, case)
    return case


def list_cases(user, store, status=None, text=None):
    """접근 가능한 케이스 목록. status/text(ID·검사구분 부분일치)로 필터."""
    guard.require(user, roles.CASE_READ)
    cases = store.query("cases")
    cases = [c for c in cases if _in_scope(user, c)]
    if status:
        cases = [c for c in cases if c["status"] == status]
    if text:
        t = text.strip().lower()
        cases = [c for c in cases
                 if t in c["case_id"].lower() or t in c["exam_type"].lower()]
    return sorted(cases, key=lambda c: c["registered_at"], reverse=True)


def _in_scope(user, case):
    try:
        _check_scope(user, case)
        return True
    except guard.PermissionDenied:
        return False


def split_tasks(cases):
    """목록을 (처리할 업무, 완료된 업무)로 구분 — A가 두 탭으로 표시."""
    todo = [c for c in cases if c["status"] in workflow.ACTIVE_STATUSES]
    done = [c for c in cases if c["status"] in workflow.DONE_STATUSES]
    return todo, done


# ---------------------------------------------------------------- 배정·상태
def assign_case(user, store, case_id, assignee_uid, now=None):
    guard.require(user, roles.CASE_ASSIGN)
    case = _load_case(store, case_id)
    _check_action(user, case, "assign")
    target = store.get("users", assignee_uid)
    if not target or target.get("role") != roles.REVIEWER:
        raise ValidationError("검토 담당자 계정만 배정할 수 있습니다.")
    prev = case.get("assignee")
    updates = {"assignee": assignee_uid}
    if case["status"] == workflow.RECEIVED:
        workflow.check_transition(
            case["status"], workflow.ASSIGNED, role=user["role"], uid=user["uid"],
            assignee=assignee_uid)
        updates["status"] = workflow.ASSIGNED
    store.update("cases", case_id, updates)
    _log(store, user, case_id, "assigned",
         detail={"from": prev, "to": assignee_uid}, now=now)
    return {**case, **updates}


def change_status(user, store, case_id, target, reason="", now=None):
    guard.require(user, roles.CASE_READ)
    case = _load_case(store, case_id)
    _check_scope(user, case)
    workflow.check_transition(
        case["status"], target, role=user["role"], uid=user["uid"],
        assignee=case.get("assignee"), reason=reason,
        has_report=bool(case.get("report")))
    store.update("cases", case_id, {"status": target})
    _log(store, user, case_id, "status_changed",
         detail={"from": case["status"], "to": target, "reason": reason}, now=now)
    return {**case, "status": target}


# ---------------------------------------------------------------- 영상 기록
def register_image_record(user, store, case_id, image_id, filename, fmt,
                          size_bytes, file_ref, now=None):
    """원본 영상 메타데이터 저장. 같은 image_id 덮어쓰기 금지."""
    guard.require(user, roles.IMAGE_REGISTER)
    case = _load_case(store, case_id)
    _check_scope(user, case)
    rec = {
        "image_id": image_id, "case_id": case_id, "filename": filename,
        "format": fmt, "size_bytes": size_bytes, "file_ref": file_ref,
        "uploaded_by": user["uid"], "uploaded_at": _now(now),
    }
    try:
        store.create("images", image_id, rec)
    except AlreadyExists:
        raise ValidationError(f"이미 등록된 영상 ID입니다: {image_id}") from None
    _log(store, user, case_id, "image_registered", image_id, now=now)
    return rec


def list_images(user, store, case_id):
    get_case(user, store, case_id)
    return store.query("images", case_id=case_id)


# ---------------------------------------------------------------- 처리 결과
def result_key(image_id, algorithm, params, roi):
    """같은 영상·알고리즘·설정·ROI면 같은 키 → 중복 기록 방지 + 재현성."""
    raw = json.dumps([image_id, algorithm, params, roi], sort_keys=True,
                     default=str)
    return hashlib.sha256(raw.encode()).hexdigest()[:24]


def save_processing_result(user, store, files, image_id, algorithm, params,
                           roi, stats, result_image, now=None):
    """처리 결과 저장: 파일 먼저 → 기록. 기록 실패 시 파일을 지워 불일치 방지.

    반환: {'result': dict, 'duplicate': bool}
    """
    guard.require(user, roles.RESULT_SAVE)
    img = store.get("images", image_id)
    if img is None:
        raise ValidationError("등록되지 않은 영상입니다.")
    case = _load_case(store, img["case_id"])
    _check_scope(user, case)
    _check_action(user, case, "save_result")

    rid = result_key(image_id, algorithm, params, roi)
    existing = store.get("results", rid)
    if existing:
        return {"result": existing, "duplicate": True}

    ref = f"{img['case_id']}/{image_id}/{rid}.npy"
    try:
        files.save_array(ref, result_image)
    except FileExistsError:
        pass  # 이전 시도에서 파일만 남은 경우: 같은 키의 같은 결과이므로 재사용
    except Exception as e:
        raise SaveFailed("결과 파일 저장에 실패했습니다.") from e

    rec = {
        "result_id": rid, "image_id": image_id, "case_id": img["case_id"],
        "algorithm": algorithm, "params": params, "roi": roi, "stats": stats,
        "result_ref": ref, "created_by": user["uid"], "created_at": _now(now),
    }
    try:
        store.create("results", rid, rec)
    except AlreadyExists:
        return {"result": store.get("results", rid), "duplicate": True}
    except Exception as e:
        files.delete(ref)  # 기록 실패 → 고아 파일 제거
        raise SaveFailed("처리 기록 저장에 실패해 결과 파일을 취소했습니다.") from e
    _log(store, user, img["case_id"], "result_saved", image_id,
         {"result_id": rid, "algorithm": algorithm}, now)
    return {"result": rec, "duplicate": False}


# ---------------------------------------------------------------- 메모·리포트
def add_memo(user, store, case_id, text, image_id=None, result_id=None,
             request_id=None, now=None):
    """검토 메모 추가. request_id(화면에서 1회 생성)로 연속 클릭 중복 방지."""
    guard.require(user, roles.MEMO_WRITE)
    text = (text or "").strip()
    if not text:
        raise ValidationError("메모 내용을 입력하세요.")
    case = _load_case(store, case_id)
    _check_scope(user, case)
    _check_action(user, case, "write_memo")
    memo = {
        "case_id": case_id, "image_id": image_id, "result_id": result_id,
        "text": text, "author": user["uid"], "created_at": _now(now),
        "revisions": [],
    }
    if request_id:
        memo_id = f"{user['uid']}-{request_id}"
        try:
            store.create("memos", memo_id, memo)
        except AlreadyExists:
            return {"id": memo_id, **store.get("memos", memo_id)}
    else:
        memo_id = store.add("memos", memo)
    _log(store, user, case_id, "memo_added", image_id, {"memo_id": memo_id}, now)
    return {"id": memo_id, **memo}


def edit_memo(user, store, memo_id, new_text, now=None):
    """작성자 본인만 수정. 이전 내용은 revisions에 보존(변경 기록)."""
    guard.require(user, roles.MEMO_WRITE)
    memo = store.get("memos", memo_id)
    if memo is None:
        raise ValidationError("메모를 찾을 수 없습니다.")
    if memo["author"] != user["uid"]:
        raise guard.PermissionDenied("본인이 작성한 메모만 수정할 수 있습니다.")
    new_text = (new_text or "").strip()
    if not new_text:
        raise ValidationError("메모 내용을 입력하세요.")
    case = _load_case(store, memo["case_id"])
    _check_action(user, case, "write_memo")
    if new_text == memo["text"]:
        return {"id": memo_id, **memo}
    revisions = memo["revisions"] + [
        {"text": memo["text"], "changed_by": user["uid"], "changed_at": _now(now)}]
    store.update("memos", memo_id, {"text": new_text, "revisions": revisions})
    _log(store, user, memo["case_id"], "memo_edited", memo["image_id"],
         {"memo_id": memo_id}, now)
    return {"id": memo_id, **memo, "text": new_text, "revisions": revisions}


def save_report(user, store, case_id, summary, now=None):
    guard.require(user, roles.REPORT_WRITE)
    summary = (summary or "").strip()
    if not summary:
        raise ValidationError("리포트 요약을 입력하세요.")
    case = _load_case(store, case_id)
    _check_scope(user, case)
    _check_action(user, case, "write_report")
    report = {"summary": summary, "author": user["uid"], "written_at": _now(now),
              "disclaimer": "교육용 모의 케이스 결과이며 진단 목적이 아닙니다."}
    store.update("cases", case_id, {"report": report})
    _log(store, user, case_id, "report_saved", now=now)
    return report


# ---------------------------------------------------------------- 조회 (A 호출)
def get_image_history(user, store, image_id):
    """영상 상세 화면용: 이미지 id 기준 처리 결과·메모·변경 이력.

    반환 key: image, results, memos, history (모두 시간순).
    """
    guard.require(user, roles.HISTORY_READ)
    img = store.get("images", image_id)
    if img is None:
        raise ValidationError("등록되지 않은 영상입니다.")
    case = _load_case(store, img["case_id"])
    _check_scope(user, case)
    by_time = lambda d: d.get("created_at") or d.get("at") or ""
    return {
        "image": img,
        "results": sorted(store.query("results", image_id=image_id), key=by_time),
        "memos": sorted(store.query("memos", image_id=image_id), key=by_time),
        "history": sorted(store.query("history", image_id=image_id), key=by_time),
    }


def list_case_memos(user, store, case_id):
    """케이스의 메모 목록(시간순). 케이스 접근 범위 안에서만 조회."""
    guard.require(user, roles.HISTORY_READ)
    case = _load_case(store, case_id)
    _check_scope(user, case)
    return sorted(store.query("memos", case_id=case_id),
                  key=lambda d: d["created_at"])


def get_case_history(user, store, case_id):
    guard.require(user, roles.HISTORY_READ)
    case = _load_case(store, case_id)
    _check_scope(user, case)
    return sorted(store.query("history", case_id=case_id), key=lambda d: d["at"])
