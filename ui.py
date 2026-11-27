import streamlit as st


def open_cases():
    st.session_state["pacs_page"] = "케이스"


def render_ui():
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

        .pacs-viewer {
            min-height: 420px;
            display: flex;
            align-items: center;
            justify-content: center;
            background-color: #111827;
            color: #aebccd;
            border-radius: 16px;
            padding: 24px;
            text-align: center;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    with st.sidebar:
        st.title("Web PACS")
        st.caption("흉부 영상 검토")
        st.divider()

        page = st.radio(
            "메뉴",
            ["홈", "케이스", "뷰어"],
            key="pacs_page",
        )

    if page == "홈":
        st.title("흉부 영상 검토")
        st.write("케이스를 선택하고 영상을 확인하세요.")

        st.button(
            "케이스 목록 보기",
            type="primary",
            on_click=open_cases,
        )

    elif page == "케이스":
        st.title("케이스")
        st.caption("등록한 케이스를 검색하고 영상을 확인합니다.")
        st.info("등록된 케이스가 없습니다.")

    elif page == "뷰어":
        st.title("영상 뷰어")

        st.markdown(
            """
            <div class="pacs-viewer">
                케이스에서 확인할 영상을 선택하세요.
            </div>
            """,
            unsafe_allow_html=True,
        )


if __name__ == "__main__":
    st.set_page_config(
        page_title="Web PACS",
        page_icon="🩻",
        layout="wide",
    )

    render_ui()