import hashlib
import json
from pathlib import Path
from uuid import uuid4

from core import roles, workflow
from services import guard, review
from services.store import AlreadyExists


ORIGINALS = Path(__file__).resolve().parents[1] / "data" / "originals"


def register_case(user, store, patient_id, case_id, exam_type, filename, data, validate):
    guard.require(user, roles.CASE_CREATE)
    guard.require(user, roles.IMAGE_REGISTER)
    patient_id, case_id, exam_type = patient_id.strip(), case_id.strip(), exam_type.strip()
    if not all((patient_id, case_id, exam_type)):
        raise review.ValidationError("환자 ID, 케이스명과 검사 구분을 입력하세요.")
    if Path(filename).suffix.lower() != ".dcm":
        raise review.ValidationError("DCM 파일을 선택하세요.")
    validate(data)

    identity = json.dumps([patient_id.casefold(), case_id.casefold()], ensure_ascii=False)
    key = hashlib.sha256(identity.encode("utf-8")).hexdigest()
    image_id = uuid4().hex
    ref = f"{image_id}.dcm"
    now = review._now()
    case = {
        "case_id": key, "case_name": case_id, "patient_id": patient_id,
        "exam_type": exam_type, "mock": True, "registered_at": now,
        "created_by": user["uid"], "assignee": None,
        "status": workflow.RECEIVED, "report": None,
    }
    image = {
        "image_id": image_id, "case_id": key, "filename": Path(filename).name,
        "format": "DICOM", "size_bytes": len(data), "file_ref": ref,
        "uploaded_by": user["uid"], "uploaded_at": now,
    }
    history = {
        "case_id": key, "image_id": image_id, "action": "case_intake",
        "by": user["uid"], "at": now, "detail": {"status": workflow.RECEIVED},
    }
    ORIGINALS.mkdir(parents=True, exist_ok=True)
    path = ORIGINALS / ref
    try:
        with path.open("xb") as handle:
            handle.write(data)
    except FileExistsError:
        raise
    except OSError:
        path.unlink(missing_ok=True)
        raise
    try:
        store.create_many([
            ("cases", key, case), ("images", image_id, image),
            ("history", uuid4().hex, history),
        ])
    except AlreadyExists:
        path.unlink(missing_ok=True)
        raise review.ValidationError("이 환자에게 이미 같은 이름의 케이스가 있습니다.") from None
    except Exception:
        # A timed-out commit can have succeeded. Preserve the original if
        # its metadata exists or the outcome cannot be checked.
        try:
            existing = store.get("images", image_id)
        except Exception:
            raise review.SaveFailed("접수 결과를 확인할 수 없습니다. 목록을 확인하세요.") from None
        if existing != image:
            raise review.SaveFailed("접수 저장 결과를 확인할 수 없습니다. 목록을 확인하세요.") from None
    return case


def load_original(user, store, case_id, image_id):
    records = review.list_images(user, store, case_id)
    image = next((item for item in records if item["image_id"] == image_id), None)
    if image is None:
        raise review.ValidationError("등록된 영상을 찾을 수 없습니다.")
    ref = image["file_ref"]
    if ref != f"{image_id}.dcm" or Path(ref).name != ref:
        raise review.ValidationError("지원하는 DICOM 원본 경로가 아닙니다.")
    return {**image, "data": (ORIGINALS / ref).read_bytes()}
