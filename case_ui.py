from collections import Counter
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import streamlit as st

from page_meta import (
    PAGE_ICONS,
    REGISTER_PAGE,
    SEARCH_PAGE,
    VIEWER_PAGE,
    STATUSES,
    case_status_display,
)
from viewer_ui import (
    case_storage_key,
    draw_rois,
    read_display_image,
    render_review_memos,
    render_roi_legend,
    render_roi_stats,
    valid_roi,
)


from viewer_processing import ALGORITHM_LABELS
EXAM_TYPES = ("X-ray", "CT", "MRI", "초음파", "기타")
KST = timezone(timedelta(hours=9), name="KST")


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def format_time(value):
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value)
        except ValueError:
            return "—"

    if not isinstance(value, datetime) or value.tzinfo is None:
        return "—"
    return value.astimezone(KST).strftime("%Y-%m-%d %H:%M:%S KST")


def format_brightness(settings):
    brightness = settings.get("brightness")
    if brightness is not None:
        return f"{brightness:+d}"
    if settings.get("compare") is False:
        return "미적용 (전후 비교 꺼짐)"
    return "기록 없음"


def exam_label(case):
    return (case.get("exam_type") or "X-ray").replace("X선", "X-ray")


def open_case_viewer(case_key):
    st.session_state["pacs_viewer_pending_case"] = case_key
    st.session_state["pacs_page"] = VIEWER_PAGE


def get_demo_patient_data():
    patients = st.session_state.setdefault("pacs_demo_patients", {})
    cases = st.session_state.setdefault("pacs_demo_cases", [])

    for case in cases:
        patient_id = case.get("patient_id")
        if patient_id:
            patients.setdefault(patient_id, {"patient_id": patient_id})

    return patients, cases


def group_cases_by_patient(cases):
    groups = {}
    for case in cases:
        patient_id = case.get("patient_id")
        if patient_id:
            groups.setdefault(patient_id, []).append(case)
    return groups


def render_case_registration(*, user=None, store=None):
    st.title(f"{PAGE_ICONS[REGISTER_PAGE]} {REGISTER_PAGE}")

    if user is not None:
        from core import roles
        from services import guard

        if not (guard.can(user, roles.CASE_CREATE) and guard.can(user, roles.IMAGE_REGISTER)):
            st.warning("케이스 등록 권한이 없습니다.")
        elif store is None:
            st.error("케이스 저장소가 연결되지 않았습니다.")
        else:
            from connected_ui import render_intake

            render_intake(user, store, EXAM_TYPES)
        return

    patients, cases = get_demo_patient_data()
    patient_key = "pacs_registration_patient"

    with st.container(border=True):
        st.subheader("환자 접수")
        with st.form("pacs_patient_registration", clear_on_submit=True):
            patient_id = st.text_input("환자 ID", placeholder="P001").strip()
            submitted = st.form_submit_button("환자 등록", type="primary")

        if submitted:
            if not patient_id:
                st.warning("환자 ID를 입력하세요.")
            else:
                existing = next(
                    (
                        key for key in patients
                        if key.casefold() == patient_id.casefold()
                    ),
                    None,
                )
                if existing is not None:
                    st.session_state[patient_key] = existing
                    st.info("이미 등록된 환자입니다. 아래에서 검사 케이스를 추가하세요.")
                else:
                    patients[patient_id] = {
                        "patient_id": patient_id,
                        "registered_at": now_iso(),
                    }
                    st.session_state[patient_key] = patient_id
                    st.success(f"{patient_id} 환자를 등록했습니다.")

    if not patients:
        st.info("환자를 먼저 등록하세요.")
        return

    groups = group_cases_by_patient(cases)
    with st.container(border=True):
        st.subheader("검사 케이스 추가")
        patient_id = st.selectbox(
            "환자 선택",
            sorted(patients, key=str.casefold),
            format_func=lambda key: f"{key} · 검사 {len(groups.get(key, []))}건",
            key=patient_key,
        )
        render_patient_case_registration(
            patient_id, cases, groups.get(patient_id, [])
        )


def render_patient_status(cases):
    if not cases:
        st.badge("검사 없음", color="gray")
        return

    counts = Counter(case.get("status") or "received" for case in cases)
    with st.container(horizontal=True, gap="xsmall"):
        for status, (label, color) in STATUSES.items():
            if status in counts:
                st.badge(f"{label} {counts[status]}건", color=color)
        other_count = sum(count for status, count in counts.items() if status not in STATUSES)
        if other_count:
            st.badge(f"기타 {other_count}건", color="gray")


def register_demo_dicom(images, case_key, uploaded):
    data = uploaded.getvalue()
    display = read_display_image(data)
    images[case_key] = {
        "name": uploaded.name,
        "file_id": uploaded.file_id,
        "data": data,
        "display": display,
        "uploaded_at": now_iso(),
    }


def render_patient_case_registration(patient_id, cases, patient_cases):
    images = st.session_state.setdefault("pacs_demo_images", {})
    with st.form(f"pacs_case_registration_{patient_id}"):
        case_id = st.text_input("케이스명", placeholder="C001").strip()
        exam_type = st.selectbox("검사 구분", EXAM_TYPES)
        uploaded = st.file_uploader("DICOM 원본 (.dcm)", type=["dcm"])
        submitted = st.form_submit_button("영상과 함께 케이스 접수", type="primary")

    if submitted:
        if not case_id:
            st.warning("케이스명을 입력하세요.")
        elif any(
            case["case_id"].casefold() == case_id.casefold()
            for case in patient_cases
        ):
            st.warning("이 환자에게 이미 같은 이름의 케이스가 있습니다.")
        elif uploaded is None:
            st.warning("접수할 DICOM 원본을 선택하세요.")
        else:
            case = {
                "case_id": case_id,
                "storage_id": uuid4().hex,
                "patient_id": patient_id,
                "exam_type": exam_type,
                "status": "received",
                "registered_at": now_iso(),
            }
            try:
                register_demo_dicom(images, case_storage_key(case), uploaded)
            except ValueError as error:
                st.warning(str(error))
            else:
                cases.append(case)
                patient_cases = [*patient_cases, case]
                st.success(f"{patient_id} 환자의 {case_id} 케이스를 접수했습니다.")

    st.markdown("**이 환자의 검사 케이스**")
    render_patient_status(patient_cases)

    for case in reversed(patient_cases):
        case_key = case_storage_key(case)
        with st.container(border=True):
            info, status, action = st.columns([3, 1, 1.5], vertical_alignment="center")
            label, color = case_status_display(case)
            info.text(f"{case['case_id']} · {exam_label(case)}")
            info.caption(format_time(case.get("registered_at")))
            status.badge(label, color=color)

            if case_key in images:
                action.button(
                    "영상처리 열기",
                    key=f"pacs_register_open_{case_key!r}",
                    on_click=open_case_viewer,
                    args=(case_key,),
                    width="stretch",
                )
            else:
                action.caption("원본 영상 미등록")
                with st.form(f"pacs_attach_original_{case_key!r}"):
                    original = st.file_uploader(
                        f"{case['case_id']} DICOM 원본 (.dcm)", type=["dcm"]
                    )
                    if st.form_submit_button("원본 영상 등록"):
                        if original is None:
                            st.warning("등록할 DICOM 원본을 선택하세요.")
                        else:
                            try:
                                register_demo_dicom(images, case_key, original)
                            except ValueError as error:
                                st.warning(str(error))
                            else:
                                st.rerun()


def get_connected_cases(user, store, *, status=None, text=None):
    from services import guard, review

    try:
        cases = review.list_cases(user, store, status=status)
        query = (text or "").strip().casefold()
        if not query:
            return cases
        return [
            case for case in cases
            if any(query in (case.get(key) or "").casefold()
                   for key in ("case_id", "case_name", "exam_type"))
        ]
    except (guard.PermissionDenied, review.ValidationError) as error:
        st.warning(str(error))
    except Exception:
        st.error("케이스 목록을 불러오지 못했습니다.")
    return None


def toggle_patient(patient_id):
    key = "pacs_search_open_patient"
    st.session_state[key] = (
        None if st.session_state.get(key) == patient_id else patient_id
    )
    st.session_state.pop("pacs_selected_case_detail", None)


def toggle_case_detail(case_key):
    key = "pacs_selected_case_detail"
    st.session_state[key] = (
        None if st.session_state.get(key) == case_key else case_key
    )


def render_case_search(*, user=None, store=None):
    st.title(f"{PAGE_ICONS[SEARCH_PAGE]} {SEARCH_PAGE}")

    if user is None:
        patients, cases = get_demo_patient_data()
        patient_ids = list(patients)
    else:
        from core import roles, workflow
        from services import guard, review

        if not guard.can(user, roles.CASE_READ):
            st.warning("케이스 조회 권한이 없습니다.")
            return
        if store is None:
            st.error("케이스 저장소가 연결되지 않았습니다.")
            return

        task = st.radio("검토 업무", ("전체 업무", "처리할 업무", "완료 업무"),
                        horizontal=True, key="pacs_case_task")
        search, state = st.columns(2)
        text = search.text_input("케이스 ID·케이스명·검사 구분 검색", key="pacs_case_text")
        status = state.selectbox(
            "상태", (None, *workflow.STATUS_LABELS),
            format_func=lambda value: workflow.STATUS_LABELS.get(value, "전체 상태"),
            key="pacs_case_status",
        )
        cases = get_connected_cases(user, store, status=status, text=text)
        if cases is None:
            return
        todo, done = review.split_tasks(cases)
        if task == "처리할 업무":
            cases = todo
        elif task == "완료 업무":
            cases = done
        cases = [
            {**case, "patient_id": case.get("patient_id") or "환자 ID 미등록"}
            for case in cases
        ]
        patient_ids = list(group_cases_by_patient(cases))

    query = st.text_input(
        "환자 ID 검색", placeholder="예: P001", key="pacs_patient_search"
    ).strip().casefold()

    matches = sorted(
        (patient_id for patient_id in patient_ids if query in patient_id.casefold()),
        key=str.casefold,
    )
    if not matches:
        st.info(
            "검색어와 일치하는 환자 ID가 없습니다."
            if query else "조회할 환자가 없습니다."
        )
        return

    groups = group_cases_by_patient(cases)
    selected = st.session_state.get("pacs_search_open_patient")
    st.caption(f"환자 {len(matches)}명 · 환자 ID를 누르면 검사 목록이 열립니다.")

    for index, patient_id in enumerate(matches):
        patient_cases = groups.get(patient_id, [])
        is_open = selected == patient_id

        with st.container(border=True, key=f"pacs_case_card_patient_{index}"):
            identity, status = st.columns([3, 2], vertical_alignment="center")
            identity.button(
                f"환자 ID : {patient_id}",
                key=f"pacs_search_patient_{patient_id}",
                type="primary" if is_open else "secondary",
                width="stretch",
                on_click=toggle_patient,
                args=(patient_id,),
            )
            with status:
                render_patient_status(patient_cases)

            if is_open:
                st.divider()
                render_patient_case_list(patient_cases, user, store)


def render_patient_case_list(cases, user, store):
    st.markdown("**검사 케이스**")
    if not cases:
        st.caption("이 환자에 등록된 검사 케이스가 없습니다.")
        return

    selected = st.session_state.get("pacs_selected_case_detail")
    ordered = sorted(
        cases, key=lambda case: str(case.get("registered_at") or ""), reverse=True
    )

    for index, case in enumerate(ordered):
        case_key = case_storage_key(case) if user is None else case["case_id"]
        label, color = case_status_display(case)
        is_open = selected == case_key
        card_state = "open" if is_open else "closed"

        with st.container(border=True, key=f"pacs_case_card_{card_state}_{index}"):
            identity, status_col, action = st.columns(
                [3, 1, 1.3], vertical_alignment="center"
            )
            case_name = case.get("case_name", case["case_id"])
            identity.text(f"{case_name} · {exam_label(case)}")
            identity.caption(f"등록 · {format_time(case.get('registered_at'))}")
            status_col.badge(label, color=color)
            action.button(
                "접기" if is_open else "상세 보기",
                key=f"pacs_case_row_{case_key!r}",
                width="stretch",
                on_click=toggle_case_detail,
                args=(case_key,),
            )

            if is_open:
                st.divider()
                render_case_detail(case, user, store)


def update_demo_case_completion(case, checkbox_key):
    completed = st.session_state[checkbox_key]
    case["status"] = "completed" if completed else "received"


def render_case_detail(case, user, store):
    if user is None:
        case_key = case_storage_key(case)
        checkbox_key = f"pacs_case_completed_{(case.get('patient_id'), case_key)!r}"
        with st.container(border=True, key="pacs_completion_panel"):
            st.checkbox(
                "**검토 완료**",
                value=case.get("status") == "completed",
                key=checkbox_key,
                on_change=update_demo_case_completion,
                args=(case, checkbox_key),
            )
        render_demo_image_detail(case_key)
        render_saved_views(case_key)
        st.button(
            "영상처리 화면 추가 등록",
            key=f"pacs_add_view_{case_key!r}",
            on_click=open_case_viewer,
            args=(case_key,),
        )
        st.divider()
        render_summary_report(case_key)
        return

    from connected_ui import render_connected_case_detail

    render_connected_case_detail(case, user, store)


def render_demo_image_detail(case_key):
    image = st.session_state.get("pacs_demo_images", {}).get(case_key)
    state = st.session_state.get("pacs_demo_view_records", {}).get(case_key, {})
    render_image_detail(
        image, state, lambda: render_review_memos(case_key, location="search_detail", list_height=220),
    )


def render_image_detail(image, state, render_memos):
    photo, details = st.columns([3, 2], gap="medium")
    csv_roi = None
    manual_roi = None

    with photo:
        st.markdown("**원본 영상**")
        if image is None:
            st.info("이 케이스에 등록된 영상이 없습니다.")
        else:
            st.caption(
                f"{image['name']} · 등록 {format_time(image.get('uploaded_at'))}"
            )
            try:
                original = read_display_image(image["data"])
            except ValueError:
                st.warning("이 DICOM의 미리보기를 표시할 수 없습니다.")
            else:
                height, width = original.shape
                if state.get("file_id") == image["file_id"]:
                    csv_value = state.get("csv_roi")
                    manual_value = state.get("manual_roi")
                    if valid_roi(csv_value, width, height):
                        csv_roi = csv_value
                    if valid_roi(manual_value, width, height):
                        manual_roi = manual_value

                st.image(
                    draw_rois(original, csv_roi, manual_roi),
                    caption=f"전체 원본 · {width} × {height}",
                    width="stretch",
                )

    with details:
        with st.container(border=True):
            st.markdown("**ROI 좌표**")
            show_roi_coordinates("청록색 · CSV 의심 영역", csv_roi)
            show_roi_coordinates("빨간색 · 직접 지정한 ROI", manual_roi)

        render_memos()


def show_roi_coordinates(label, roi):
    if roi is None:
        st.caption(f"{label} · 없음")
        return
    st.text(f"{label} · X {roi['x']}, Y {roi['y']} · {roi['width']} × {roi['height']} px")


def render_saved_views(case_key=None, *, records=None):
    st.markdown("**영상 화면 저장 기록**")
    if records is None:
        records = st.session_state.get("pacs_demo_saved_views", {}).get(case_key, [])
    if not records:
        st.caption("저장된 영상 화면이 없습니다.")
        return

    for index, record in reversed(list(enumerate(records, start=1))):
        zoom = record["zoom"]
        with st.expander(f"저장 {index} · {format_time(record['saved_at'])} · {zoom:.2f}배"):
            st.text(f"영상 파일: {record['image_name']}")
            if record.get("created_by"):
                st.text(f"처리 작성자: {record['created_by']}")
            st.markdown("**저장 당시 처리 파라미터**")
            algorithm = record.get("algorithm")
            if algorithm in ALGORITHM_LABELS:
                st.text(ALGORITHM_LABELS[algorithm])
                for name, value in record.get("algorithm_params", {}).items():
                    st.text(f"{name} · {value}")
            elif record.get("brightness") is not None:
                st.text(f"미리보기 밝기: {format_brightness(record)}")
            else:
                st.text("미적용")

            st.markdown("**저장 당시 화면 설정**")
            st.text(f"확대 배율: {zoom:.2f}배")
            x, y = record.get("x_position"), record.get("y_position")
            if x is not None and y is not None:
                st.text(f"화면 위치: 좌우 {x:.1f}% · 상하 {y:.1f}%")

            show_roi_coordinates("CSV 의심 영역", record.get("csv_roi"))
            show_roi_coordinates("직접 지정한 ROI", record.get("manual_roi"))

            if record.get("compare") and record.get("paired", True):
                legacy_label = "밝기 미리보기" if record.get("brightness") is not None else "저장 영상"
                result_label = ALGORITHM_LABELS.get(algorithm, legacy_label)
                st.caption(f"왼쪽 원본 · 오른쪽 {result_label}")
            threshold = record.get("otsu_threshold")
            if threshold is not None:
                st.caption(f"Otsu 임곗값 {threshold:.0f}")
            if record.get("roi_stats"):
                st.markdown("**저장 당시 ROI 분석**")
                render_roi_stats(record["roi_stats"])
            if record.get("csv_roi") or record.get("manual_roi"):
                if record.get("roi_palette") == "teal-red":
                    render_roi_legend()
                elif record.get("roi_palette") == "purple-red":
                    st.caption("보라색 · CSV 의심 영역 / 빨간색 · 직접 지정한 ROI")
                else:
                    st.caption("이 저장본에는 저장 당시의 ROI 색상이 표시됩니다.")
            preview = record["png"]
            if callable(preview):
                preview = preview()
            if preview is not None:
                st.image(preview, width="stretch")


def render_summary_report(case_key):
    st.markdown("**요약 리포트**")
    reports = st.session_state.setdefault("pacs_demo_case_reports", {})
    report = reports.get(case_key, {})

    with st.form(f"pacs_summary_{case_key!r}"):
        summary = st.text_area(
            "검토 결과 요약",
            value=report.get("summary", ""),
            placeholder="검토한 영상, 적용한 설정, 확인한 내용을 정리하세요.",
            max_chars=4000,
            height=140,
        ).strip()
        submitted = st.form_submit_button("요약 리포트 저장", type="primary")

    if submitted:
        if summary:
            report = {"summary": summary, "written_at": now_iso()}
            reports[case_key] = report
            st.success("요약 리포트를 저장했습니다.")
        else:
            st.warning("요약 리포트 내용을 입력하세요.")

    if report:
        with st.container(border=True):
            st.caption(f"마지막 저장 · {format_time(report['written_at'])}")
            st.text(report["summary"])
    else:
        st.caption("저장된 요약 리포트가 없습니다.")


def render_connected_history(case_id, user, store):
    from services import guard, review

    st.markdown("**변경 이력**")
    try:
        history = review.get_case_history(user, store, case_id)
    except (guard.PermissionDenied, review.ValidationError) as error:
        st.warning(str(error))
        return
    except Exception:
        st.error("변경 이력을 불러오지 못했습니다.")
        return

    if not history:
        st.caption("기록된 변경 이력이 없습니다.")
        return

    st.dataframe(
        [
            {
                "시간": format_time(entry["at"]),
                "작업": entry["action"],
                "작성자": entry["by"],
                "상세": str(entry["detail"]),
            }
            for entry in history
        ],
        width="stretch",
        hide_index=True,
    )