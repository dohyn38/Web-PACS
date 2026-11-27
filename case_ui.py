import streamlit as st


STATUS_LABELS = {
    None: "전체",
    "received": "접수",
    "assigned": "배정됨",
    "in_review": "검토 중",
    "completed": "완료",
}


def open_case_viewer(case_id):
    st.session_state["pacs_viewer_pending_case"] = case_id
    st.session_state["pacs_page"] = "뷰어"


def render_cases(*, can_create=False, user=None, store=None):
    st.title("케이스")

    if user is None:
        render_demo_cases(can_create)
    elif store is None:
        st.error("케이스 저장소가 연결되지 않았습니다.")
    else:
        render_connected_cases(user, store, can_create)


def render_filters(placeholder, key_prefix):
    search_col, status_col = st.columns([2, 1])
    query = search_col.text_input(
        "케이스 검색", placeholder=placeholder, key=f"{key_prefix}_query"
    ).strip()
    status = status_col.selectbox(
        "진행 상태",
        options=list(STATUS_LABELS),
        format_func=STATUS_LABELS.__getitem__,
        key=f"{key_prefix}_status",
    )
    return query, status


def render_case_form(key, field_label, placeholder):
    with st.expander("새 케이스 등록"):
        with st.form(key):
            case_id = st.text_input("케이스 ID", placeholder="case_001")
            field_value = st.text_input(field_label, placeholder=placeholder)
            submitted = st.form_submit_button("등록", type="primary")
    return submitted, case_id.strip(), field_value.strip()


def render_case_list(cases, field, field_label, key_prefix, *, filtered):
    if not cases:
        message = (
            "검색 조건에 맞는 케이스가 없습니다."
            if filtered
            else "표시할 케이스가 없습니다."
        )
        st.info(message)
        return None

    rows = []
    for case in cases:
        status = case.get("status", "received")
        rows.append({
            "케이스 ID": case["case_id"],
            field_label: case[field],
            "상태": STATUS_LABELS.get(status, status),
        })
    st.table(rows)

    cases_by_id = {case["case_id"]: case for case in cases}
    selected_id = st.selectbox(
        "상세 보기",
        options=list(cases_by_id),
        index=None,
        placeholder="케이스를 선택하세요",
        key=f"{key_prefix}_selected_case",
    )
    if selected_id is None:
        return None

    case = cases_by_id[selected_id]
    status = case.get("status", "received")
    st.subheader(f"케이스 {selected_id}")
    st.text(f"{field_label}: {case[field]}")
    st.text(f"상태: {STATUS_LABELS.get(status, status)}")
    return case


def render_demo_cases(can_create):
    st.caption("개발용 케이스를 등록하고 검색합니다.")
    cases = st.session_state.setdefault("pacs_demo_cases", [])

    if can_create:
        submitted, case_id, patient_id = render_case_form(
            "pacs_demo_case_form", "환자 ID", "patient_001"
        )
        if submitted:
            if not case_id or not patient_id:
                st.warning("케이스 ID와 환자 ID를 모두 입력하세요.")
            elif any(case["case_id"] == case_id for case in cases):
                st.warning("이미 등록된 케이스 ID입니다.")
            else:
                cases.append({
                    "case_id": case_id,
                    "patient_id": patient_id,
                    "status": "received",
                })
                st.success(f"{case_id} 케이스를 등록했습니다.")

    query, status = render_filters("케이스 ID 또는 환자 ID", "pacs_demo")
    search = query.casefold()
    matches = [
        case for case in cases
        if (status is None or case.get("status", "received") == status)
        and (
            search in case["case_id"].casefold()
            or search in case["patient_id"].casefold()
        )
    ]

    selected = render_case_list(
        matches, "patient_id", "환자 ID", "pacs_demo",
        filtered=bool(query) or status is not None,
    )
    if selected is not None:
        st.button(
            "영상 보기",
            on_click=open_case_viewer,
            args=(selected["case_id"],),
        )


def render_connected_cases(user, store, can_create):
    from services import guard, review

    if can_create:
        submitted, case_id, exam_type = render_case_form(
            "pacs_connected_case_form", "검사 구분", "흉부 X선"
        )
        if submitted:
            try:
                case = review.create_case(user, store, case_id, exam_type)
            except (guard.PermissionDenied, review.ValidationError) as error:
                st.warning(str(error))
            except Exception:
                st.error("케이스 등록 완료 여부를 확인할 수 없습니다. 목록을 확인하세요.")
            else:
                st.success(f"{case['case_id']} 케이스를 등록했습니다.")

    query, status = render_filters("케이스 ID 또는 검사 구분", "pacs_connected")

    try:
        cases = review.list_cases(user, store, status=status, text=query or None)
    except (guard.PermissionDenied, review.ValidationError) as error:
        st.warning(str(error))
        return
    except Exception:
        st.error("케이스 목록을 불러오지 못했습니다.")
        return

    selected = render_case_list(
        cases, "exam_type", "검사 구분", "pacs_connected",
        filtered=bool(query) or status is not None,
    )
    if selected is None or "history:read" not in user.get("permissions", ()):
        return

    st.markdown("**변경 이력**")
    try:
        history = review.get_case_history(user, store, selected["case_id"])
    except (guard.PermissionDenied, review.ValidationError) as error:
        st.warning(str(error))
        return
    except Exception:
        st.error("변경 이력을 불러오지 못했습니다.")
        return

    if not history:
        st.info("기록된 변경 이력이 없습니다.")
        return

    st.dataframe(
        [
            {
                "시간": entry["at"],
                "작업": entry["action"],
                "작성자": entry["by"],
                "상세": str(entry["detail"]),
            }
            for entry in history
        ],
        width="stretch",
        hide_index=True,
    )