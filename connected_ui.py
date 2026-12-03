from pathlib import Path
from uuid import uuid4

import streamlit as st

from core import roles, workflow
from page_meta import VIEWER_PAGE, case_status_display
from services import guard, intake, review
from services.files import LocalFileStore


FILES = LocalFileStore(Path(__file__).resolve().parent / "data" / "results")
VIEW_KEY = "pacs_view"


def submit(action, *args, **kwargs):
    try:
        return action(*args, **kwargs)
    except (guard.AuthError, guard.PermissionDenied, workflow.WorkflowError,
            review.ValidationError, review.SaveFailed, ValueError) as error:
        st.error(str(error))
    except Exception:
        st.error("작업을 완료하지 못했습니다. 목록과 저장 상태를 확인하세요.")
    return None


def render_intake(user, store, exam_types):
    from case_ui import exam_label, format_time, group_cases_by_patient, render_patient_status
    from viewer_ui import read_display_image

    cases = submit(review.list_cases, user, store)
    if cases is None:
        return
    groups = group_cases_by_patient(cases)
    pending = st.session_state.setdefault("pacs_connected_intake_patients", set())
    patient_key = "pacs_connected_intake_patient"

    with st.container(border=True):
        st.subheader("환자 접수")
        with st.form("pacs_connected_patient_registration", clear_on_submit=True):
            patient_id = st.text_input("환자 ID", placeholder="P001").strip()
            registered = st.form_submit_button("환자 등록", type="primary")
        if registered:
            if not patient_id:
                st.warning("환자 ID를 입력하세요.")
            else:
                known = {patient.casefold(): patient for patient in groups.keys() | pending}
                patient_id = known.get(patient_id.casefold(), patient_id)
                pending.add(patient_id)
                st.session_state[patient_key] = patient_id

    patients = sorted(groups.keys() | pending, key=str.casefold)
    if not patients:
        st.info("환자를 먼저 등록하세요.")
        return

    with st.container(border=True):
        st.subheader("검사 케이스 추가")
        patient = st.selectbox(
            "환자 선택", patients, key=patient_key,
            format_func=lambda key: f"{key} · 검사 {len(groups.get(key, []))}건",
        )
        patient_cases = groups.get(patient, [])
        with st.form(f"pacs_connected_intake_{patient}"):
            case_name = st.text_input("케이스명", placeholder="C001")
            exam = st.selectbox("검사 구분", exam_types)
            uploaded = st.file_uploader("DICOM 원본 (.dcm)", type=["dcm"])
            submitted = st.form_submit_button("영상과 함께 케이스 접수", type="primary")
        if submitted:
            if uploaded is None:
                st.warning("접수할 DICOM 원본을 선택하세요.")
            else:
                case = submit(intake.register_case, user, store, patient, case_name,
                              exam, uploaded.name, uploaded.getvalue(), read_display_image)
                if case:
                    pending.discard(patient)
                    st.rerun()

        st.markdown("**이 환자의 검사 케이스**")
        render_patient_status(patient_cases)
        for case in patient_cases:
            with st.container(border=True):
                info, status = st.columns([3, 1], vertical_alignment="center")
                name = case.get("case_name", case["case_id"])
                info.text(f"{name} · {exam_label(case)}")
                info.caption(format_time(case.get("registered_at")))
                label, color = case_status_display(case)
                status.badge(label, color=color)


def render_review_actions(case, user, store):
    cid, status = case["case_id"], case["status"]
    st.caption("검토 담당자 · " + (case.get("assignee") or "미배정"))
    if guard.can(user, roles.CASE_ASSIGN) and workflow.action_allowed(status, "assign"):
        accounts = submit(store.query, "users", role=roles.REVIEWER) or []
        by_uid = {account["id"]: account for account in accounts}
        assignee = st.selectbox(
            "검토 담당자", list(by_uid), index=None, key=f"pacs_assignee_{cid}",
            format_func=lambda uid: by_uid[uid].get("email") or uid,
        )
        if st.button("담당자 배정", key=f"pacs_assign_{cid}", disabled=assignee is None):
            if submit(review.assign_case, user, store, cid, assignee):
                st.rerun()

    if guard.can(user, roles.CASE_REOPEN) and workflow.action_allowed(status, "reopen"):
        with st.form(f"pacs_reopen_{cid}"):
            reason = st.text_input("재검토 사유")
            if st.form_submit_button("재검토 요청"):
                if submit(review.change_status, user, store, cid, workflow.IN_REVIEW, reason):
                    st.rerun()

    if case.get("assignee") == user["uid"] and guard.can(user, roles.REVIEW_START):
        if workflow.action_allowed(status, "start_review"):
            if st.button("검토 시작", key=f"pacs_start_{cid}", type="primary"):
                if submit(review.change_status, user, store, cid, workflow.IN_REVIEW):
                    st.rerun()


def can_review(case, user, permission, action):
    return (case.get("assignee") == user["uid"]
            and guard.can(user, permission)
            and workflow.action_allowed(case["status"], action))


def render_completion(case, user, store):
    cid = case["case_id"]
    completed = case["status"] == workflow.COMPLETED
    allowed = can_review(case, user, roles.REVIEW_COMPLETE, "complete")
    with st.container(border=True, key="pacs_completion_panel"):
        checked = st.checkbox(
            "**검토 완료**", value=completed,
            key=f"pacs_connected_complete_{cid}_{case['status']}",
            disabled=not (allowed and case.get("report")),
        )
        if allowed and not case.get("report"):
            st.caption("요약 리포트를 저장하면 완료를 체크할 수 있습니다.")
        if checked and allowed and case.get("report"):
            if submit(review.change_status, user, store, cid, workflow.COMPLETED):
                st.rerun()


def render_connected_memos(case, user, store, *, location, image_id=None, list_height=240):
    from case_ui import format_time

    cid = case["case_id"]
    with st.container(border=True):
        st.markdown("**검토 메모**")
        if can_review(case, user, roles.MEMO_WRITE, "write_memo"):
            request_key = f"pacs_memo_request_{location}_{cid}_{image_id}"
            if request_key not in st.session_state:
                st.session_state[request_key] = uuid4().hex

            with st.form(f"pacs_connected_memo_{location}_{cid}", clear_on_submit=True):
                text = st.text_area("새 메모", max_chars=1000, height=100)
                if st.form_submit_button("메모 저장", type="primary"):
                    memo = submit(
                        review.add_memo, user, store, cid, text, image_id=image_id,
                        request_id=st.session_state[request_key],
                    )
                    if memo is not None:
                        st.session_state[request_key] = uuid4().hex
                        st.success("메모를 저장했습니다.")
        memos = submit(review.list_case_memos, user, store, cid)
        if not memos:
            st.caption("저장된 메모가 없습니다.")
        else:
            with st.container(height=list_height, border=False):
                for index, memo in enumerate(memos):
                    if index:
                        st.divider()
                    st.caption(format_time(memo.get("created_at")))
                    st.text(memo["text"])
                    for revision in memo.get("revisions", []):
                        st.caption(f"수정 전 · {format_time(revision['changed_at'])}")
                        st.text(revision["text"])
                    if (memo["author"] == user["uid"]
                            and can_review(case, user, roles.MEMO_WRITE, "write_memo")):
                        with st.form(f"pacs_edit_memo_{memo['id']}"):
                            updated = st.text_area("메모 수정", value=memo["text"], max_chars=1000)
                            if st.form_submit_button("수정 저장"):
                                if submit(review.edit_memo, user, store, memo["id"], updated):
                                    st.rerun()


def saved_result_preview(result, item, settings):
    from viewer_ui import crop_size, draw_rois, make_saved_view, read_display_image

    saved = FILES.load_array(result["result_ref"])
    if not settings.get("compare") and "view" not in result and VIEW_KEY not in (result.get("stats") or {}):
        return saved
    if result["algorithm"] == "saved_comparison" or item is None:
        return saved
    original = read_display_image(item["data"])
    height, width = original.shape
    crop_w, crop_h = crop_size(width, height, settings["zoom"])
    x = round((width - crop_w) * settings.get("x_position", 50) / 100)
    y = round((height - crop_h) * settings.get("y_position", 50) / 100)
    viewport = slice(y, y + crop_h), slice(x, x + crop_w)
    rois = settings.get("csv_roi"), settings.get("manual_roi")
    left = draw_rois(original, *rois)[viewport]
    right = draw_rois(saved, *rois)[viewport] if settings.get("compare") else None
    return make_saved_view(left, right)


def render_connected_case_detail(case, user, store):
    from case_ui import render_connected_history, render_image_detail, render_saved_views

    cid = case["case_id"]
    case = submit(review.get_case, user, store, cid)
    if case is None:
        return
    render_review_actions(case, user, store)
    render_completion(case, user, store)

    images = submit(review.list_images, user, store, cid) or []
    if len(images) > 1:
        by_id = {image["image_id"]: image for image in images}
        image_id = st.selectbox("등록 영상", list(by_id),
                               format_func=lambda key: by_id[key]["filename"],
                               key=f"pacs_detail_image_{cid}")
    else:
        image_id = images[0]["image_id"] if images else None
    item, state, records = None, {}, []
    if image_id:
        item = submit(intake.load_original, user, store, cid, image_id)
        if item:
            item = {**item, "name": item["filename"], "file_id": image_id}
        if guard.can(user, roles.HISTORY_READ):
            history = submit(review.get_image_history, user, store, image_id)
            for result in history["results"] if history else []:
                stats = dict(result.get("stats") or {})
                view = stats.pop(VIEW_KEY, None) or result.get("view")
                settings = dict(view or {})
                algorithm = result["algorithm"]
                if algorithm not in {"saved_comparison", "original_view"}:
                    settings["algorithm"] = algorithm
                    settings["algorithm_params"] = result.get("params") or {}
                    settings["roi_stats"] = stats
                    settings.setdefault("compare", True)
                elif view is None:
                    settings = dict(result.get("params") or {})
                else:
                    settings["roi_stats"] = stats
                settings.setdefault("zoom", 1.0)
                records.append({
                    **settings,
                    "saved_at": result.get("created_at"),
                    "created_by": result.get("created_by"),
                    "image_name": next(image["filename"] for image in images if image["image_id"] == image_id),
                    "paired": settings.get("compare", algorithm != "original_view"),
                    "png": lambda result=result, settings=settings: submit(
                        saved_result_preview, result, item, settings,
                    ),
                })
            if records:
                state = {**records[-1], "file_id": image_id}

    render_image_detail(
        item, state, lambda: render_connected_memos(
            case, user, store, location="search", image_id=image_id, list_height=220,
        ),
    )
    render_saved_views(records=records)
    if image_id and guard.can(user, roles.REVIEW_START):
        if st.button("영상처리 화면 열기", key=f"pacs_open_review_{cid}"):
            st.session_state["pacs_connected_pending_case"] = cid
            st.session_state["pacs_page"] = VIEWER_PAGE
            st.rerun()

    st.divider()
    st.markdown("**요약 리포트**")
    summary = (case.get("report") or {}).get("summary", "")

    if can_review(case, user, roles.REPORT_WRITE, "write_report"):
        saved_key = f"pacs_connected_report_saved_{cid}"
        saved = st.session_state.pop(saved_key, False)

        with st.form(f"pacs_connected_report_{cid}"):
            text = st.text_area("리포트 요약", value=summary)
            button_col, status_col = st.columns([1, 3], vertical_alignment="center")

            with button_col:
                submitted = st.form_submit_button(
                    "요약 리포트 저장",
                    type="primary",
                )

            if submitted:
                if submit(review.save_report, user, store, cid, text):
                    st.session_state[saved_key] = True
                    st.rerun()

            if saved and not submitted:
                status_col.success("저장완료")

    elif summary:
        st.text(summary)
    else:
        st.caption("저장된 요약 리포트가 없습니다.")

    if guard.can(user, roles.HISTORY_READ):
        render_connected_history(cid, user, store)


def render_connected_viewer(user, store, find_regions):
    from viewer_ui import read_display_image, render_image_panel

    cases = submit(review.list_cases, user, store) or []
    if not cases:
        st.info("배정된 케이스가 없습니다.")
        return
    patients = sorted({case.get("patient_id") or "환자 ID 미등록" for case in cases})
    pending = st.session_state.pop("pacs_connected_pending_case", None)
    pending_case = next((case for case in cases if case["case_id"] == pending), None)
    patient_key = "pacs_connected_review_patient"
    if pending_case:
        st.session_state[patient_key] = pending_case.get("patient_id") or "환자 ID 미등록"
    patient = st.selectbox("환자 ID 선택", patients, key=patient_key)
    by_id = {case["case_id"]: case for case in cases
             if (case.get("patient_id") or "환자 ID 미등록") == patient}
    case_key = f"pacs_connected_review_case_{patient}"
    if pending_case:
        st.session_state[case_key] = pending
    cid = st.selectbox(
        "검사 케이스 선택", list(by_id), key=case_key,
        format_func=lambda key: (
            f"[{case_status_display(by_id[key])[0]}] "
            f"{by_id[key].get('case_name', key)} · {by_id[key]['exam_type']}"
        ),
    )
    if cid is None:
        return
    images = submit(review.list_images, user, store, cid) or []
    if not images:
        st.info("등록된 DICOM 원본이 없습니다.")
        return
    records = {image["image_id"]: image for image in images}
    image_id = st.selectbox(
        "등록 영상", list(records), format_func=lambda key: records[key]["filename"],
        key=f"pacs_connected_image_{cid}",
    )
    item = submit(intake.load_original, user, store, cid, image_id)
    if item is None:
        return
    original = submit(read_display_image, item["data"])
    if original is None:
        return
    label, color = case_status_display(by_id[cid])
    st.badge(label, color=color)
    st.text(f"현재 영상: {item['filename']}")
    case = by_id[cid]
    can_save = can_review(case, user, roles.RESULT_SAVE, "save_result")

    def save(settings, processed):
        view = {key: settings[key] for key in (
            "csv_roi", "manual_roi", "zoom", "x_position", "y_position",
            "compare", "roi_palette",
        )}
        selected_roi = settings["manual_roi"] or settings["csv_roi"]
        roi = None
        if selected_roi is not None:
            roi = {
                "x": int(selected_roi["x"]),
                "y": int(selected_roi["y"]),
                "w": int(selected_roi["width"]),
                "h": int(selected_roi["height"]),
            }
        result = submit(
            review.save_processing_result, user, store, FILES,
            image_id, settings["algorithm"] or "original_view",
            settings["algorithm_params"], roi,
            {**settings["roi_stats"], VIEW_KEY: view}, processed,
        )
        if result is not None:
            if result["duplicate"]:
                st.info("같은 영상·알고리즘·설정·ROI의 결과가 이미 저장되어 있습니다.")
            else:
                st.success("저장됐습니다.")

    render_image_panel(
        original, {"name": item["filename"], "file_id": image_id},
        ("case", cid), find_regions, save_result=save if can_save else None,
        exam_type=case.get("exam_type"),
        save_disabled_reason=None if can_save else (
            "배정된 검토자가 검토 중인 케이스에서 저장할 수 있습니다."
        ),
    )
    st.divider()
    render_connected_memos(case, user, store, location="viewer", image_id=image_id)