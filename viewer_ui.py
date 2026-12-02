        "roi_palette": "teal-red",
    }
    records[case_key] = settings
    left = full_left[viewport]
    right = full_right[viewport] if full_right is not None else None

    with image_area:
        st.caption(f"확대 배율 · {zoom:.2f}배")
        reset_column, save_column = st.columns(2, gap="small")
        with reset_column:
            st.button(
                "전체 영상으로 돌아가기",
                key=f"pacs_reset_{image_key}",
                on_click=reset_view,
                width="content",
            )

        with save_column:
            render_save_controls(
                image_key, case_key, image["name"], settings, left, right,
                processed, save_result, save_disabled_reason or processing_error,
            )

        if processing_error and not invalid_roi:
            st.error(processing_error)
        if full_right is not None:
            st.caption(f"왼쪽 원본 · 오른쪽 {ALGORITHM_LABELS[algorithm]}")
        render_smooth_image(
            full_left, full_right, zoom, x, y, drag_mode, image_key, settings,
            on_action=on_canvas_action,
        )
        if stats:
            with st.expander(f"{'처리 후' if compare else '원본'} ROI 분석", expanded=True):
                render_roi_stats(stats)


def render_viewer(find_regions=None):
    st.title(f"{PAGE_ICONS[VIEWER_PAGE]} {VIEWER_PAGE}")
    cases = st.session_state.get("pacs_demo_cases", [])
    patients = st.session_state.get("pacs_demo_patients", {})
    cases_by_key = {case_storage_key(case): case for case in cases}
    cases_by_patient = {patient_id: [] for patient_id in patients}

    for case in cases:
        patient_id = case.get("patient_id")
        if patient_id:
            cases_by_patient.setdefault(patient_id, []).append(case_storage_key(case))

    if not cases_by_patient:
        st.info("환자 접수·케이스 등록에서 환자를 먼저 등록하세요.")
        return

    patient_key = "pacs_viewer_patient"
    pending_case = st.session_state.pop("pacs_viewer_pending_case", None)
    pending_patient = cases_by_key.get(pending_case, {}).get("patient_id")

    if pending_patient in cases_by_patient:
        st.session_state[patient_key] = pending_patient
    elif st.session_state.get(patient_key) not in cases_by_patient:
        st.session_state.pop(patient_key, None)

    patient_id = st.selectbox(
        "환자 ID 선택", sorted(cases_by_patient, key=str.casefold),
        index=None, placeholder="환자를 먼저 선택하세요", key=patient_key,
    )
    if patient_id is None:
        return

    case_keys = cases_by_patient[patient_id]
    if not case_keys:
        st.info("이 환자에게 등록된 검사 케이스가 없습니다.")
        return

    selection_key = f"pacs_viewer_case_for_{patient_id}"
    if pending_case in case_keys:
        st.session_state[selection_key] = pending_case
    elif st.session_state.get(selection_key) not in case_keys:
        st.session_state.pop(selection_key, None)

    def case_label(key):
        case = cases_by_key[key]
        exam = (case.get("exam_type") or "X-ray").replace("X선", "X-ray")
        label, _ = case_status_display(case)
        return f"[{label}] {case['case_id']} · {exam}"

    case_key = st.selectbox(
        "검사 케이스 선택", case_keys, index=None, format_func=case_label,
        placeholder="이 환자의 검사 케이스를 선택하세요", key=selection_key,
    )
    if case_key is None:
        return

    label, color = case_status_display(cases_by_key[case_key])
    st.badge(label, color=color)

    image = st.session_state.get("pacs_demo_images", {}).get(case_key)
    if image is None:
        st.info("등록된 원본 영상이 없습니다. 케이스 접수 화면에서 DICOM을 등록하세요.")
    else:
        st.text(f"현재 영상: {image['name']}")
        try:
            if "display" not in image:
                image["display"] = read_display_image(image["data"])
            original = image["display"]
        except ValueError as error:
            st.error(str(error))
        else:
            render_image_panel(
                original, image, case_key, find_regions,
                exam_type=cases_by_key[case_key].get("exam_type") or "X-ray",
            )

    st.divider()
    render_review_memos(case_key, location="viewer", list_height=240)