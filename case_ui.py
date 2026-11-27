import streamlit as st


def render_cases(*, can_create=False, user=None, store=None):
    st.title("케이스")

    if user is None:
        render_demo_cases(can_create)
    elif store is None:
        st.error("케이스 저장소가 연결되지 않았습니다.")
    else:
        render_connected_cases(user, store, can_create)


def render_demo_cases(can_create):
    st.caption("개발용 케이스를 등록하고 검색합니다.")
    cases = st.session_state.setdefault("pacs_demo_cases", [])

    if can_create:
        with st.expander("새 케이스 등록"):
            with st.form("pacs_demo_case_form"):
                case_id = st.text_input("케이스 ID", placeholder="case_001")
                patient_id = st.text_input("환자 ID", placeholder="patient_001")
                submitted = st.form_submit_button("등록", type="primary")

            if submitted:
                case_id = case_id.strip()
                patient_id = patient_id.strip()

                if not case_id or not patient_id:
                    st.warning("케이스 ID와 환자 ID를 모두 입력하세요.")
                elif any(case["case_id"] == case_id for case in cases):
                    st.warning("이미 등록된 케이스 ID입니다.")
                else:
                    cases.append({"case_id": case_id, "patient_id": patient_id})
                    st.success(f"{case_id} 케이스를 등록했습니다.")

    query = st.text_input(
        "케이스 검색", placeholder="케이스 ID 또는 환자 ID"
    ).strip().casefold()

    matches = [
        case for case in cases
        if query in case["case_id"].casefold()
        or query in case["patient_id"].casefold()
    ]

    if matches:
        st.table(matches)
    elif cases:
        st.info("검색 결과가 없습니다.")
    else:
        st.info("등록된 케이스가 없습니다.")


def render_connected_cases(user, store, can_create):
    from services import guard, review

    if can_create:
        with st.expander("새 케이스 등록"):
            with st.form("pacs_connected_case_form"):
                case_id = st.text_input("케이스 ID", placeholder="case_001")
                exam_type = st.text_input("검사 구분", placeholder="흉부 X선")
                submitted = st.form_submit_button("등록", type="primary")

            if submitted:
                try:
                    case = review.create_case(user, store, case_id, exam_type)
                except (guard.PermissionDenied, review.ValidationError) as error:
                    st.warning(str(error))
                except Exception:
                    st.error("케이스 등록 완료 여부를 확인할 수 없습니다. 목록을 확인하세요.")
                else:
                    st.success(f"{case['case_id']} 케이스를 등록했습니다.")

    query = st.text_input(
        "케이스 검색", placeholder="케이스 ID 또는 검사 구분"
    ).strip()

    try:
        cases = review.list_cases(user, store, text=query or None)
    except (guard.PermissionDenied, review.ValidationError) as error:
        st.warning(str(error))
        return
    except Exception:
        st.error("케이스 목록을 불러오지 못했습니다.")
        return

    if not cases:
        st.info("검색 결과가 없습니다." if query else "조회할 케이스가 없습니다.")
        return

    st.table([
        {
            "케이스 ID": case["case_id"],
            "검사 구분": case["exam_type"],
            "상태": case["status"],
        }
        for case in cases
    ])