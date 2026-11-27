import streamlit as st


def render_cases(*, can_create=False):
    st.title("케이스")
    st.caption("교육용 케이스를 검색합니다.")

    cases = st.session_state.setdefault("pacs_demo_cases", [])

    if can_create:
        with st.expander("새 케이스 등록"):
            with st.form("pacs_case_form"):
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

    query = st.text_input("케이스 검색", placeholder="케이스 ID 또는 환자 ID")
    query = query.strip().casefold()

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