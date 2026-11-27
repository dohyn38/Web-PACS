import streamlit as st

from case_ui import render_cases
from viewer_ui import render_viewer


def open_cases():
    st.session_state["pacs_page"] = "케이스"


def render_ui(user=None, *, store=None):
    st.markdown(
        """
        <style>
        .stApp {
            background-color: #f5f7fa;
            color: #172033;
        }

        [data-testid="stSidebar"] {
            background-color: #ffffff;
            border-right: 1px solid #e5e9ef;
        }

        .block-container {
            padding-top: 3rem;
            max-width: 1400px;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    demo_mode = user is None
    permissions = () if demo_mode else user.get("permissions", ())
    can_read_cases = demo_mode or "case:read" in permissions
    can_create_cases = demo_mode or "case:create" in permissions

    pages = ["홈"]
    if can_read_cases:
        pages.extend(["케이스", "뷰어"])

    if st.session_state.get("pacs_page") not in pages:
        st.session_state["pacs_page"] = "홈"

    with st.sidebar:
        st.title("Web PACS")
        st.caption("개발용 미리보기" if demo_mode else user.get("email", ""))
        st.divider()
        page = st.radio("메뉴", pages, key="pacs_page")

    if page == "홈":
        st.title("흉부 영상 검토")
        if can_read_cases:
            st.write("케이스를 선택하고 영상을 확인하세요.")
            st.button(
                "케이스 목록 보기",
                type="primary",
                on_click=open_cases,
            )
        else:
            st.info("케이스 조회 권한이 없습니다.")

    elif page == "케이스":
        render_cases(can_create=can_create_cases, user=user, store=store)

    elif page == "뷰어":
        if demo_mode:
            render_viewer()
        else:
            st.info("등록된 케이스의 영상 조회는 뷰어 연동 단계에서 제공됩니다.")


if __name__ == "__main__":
    st.set_page_config(
        page_title="Web PACS",
        page_icon="🩻",
        layout="wide",
    )
    render_ui()