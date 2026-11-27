import csv
from pathlib import Path

import streamlit as st

from case_ui import render_cases
from viewer_ui import render_viewer


CSV_PATH = Path(__file__).resolve().parent / "data" / "stage_2_train_labels.csv"


@st.cache_data(show_spinner=False)
def load_demo_regions(csv_data):
    text = csv_data.decode("utf-8-sig")
    reader = csv.DictReader(text.splitlines())
    required = {"patientId", "x", "y", "width", "height", "Target"}

    if not required.issubset(reader.fieldnames or []):
        raise ValueError("CSV에 필수 열이 없습니다.")

    regions_by_id = {}
    for row in reader:
        patient_id = (row["patientId"] or "").strip().lower()
        if not patient_id or (row["Target"] or "").strip() != "1":
            continue

        try:
            roi = {
                key: int(row[key])
                for key in ("x", "y", "width", "height")
            }
        except (TypeError, ValueError):
            continue

        regions_by_id.setdefault(patient_id, []).append(roi)

    return regions_by_id


def get_demo_region_lookup():
    try:
        regions_by_id = load_demo_regions(CSV_PATH.read_bytes())
    except FileNotFoundError:
        st.caption("의심 영역을 보려면 data/stage_2_train_labels.csv를 넣으세요.")
        return None
    except (OSError, ValueError, csv.Error):
        st.warning("의심 영역 CSV를 읽을 수 없습니다. 파일 형식을 확인하세요.")
        return None

    def find_regions(dataset_id, width, height):
        return [
            roi
            for roi in regions_by_id.get(dataset_id.strip().lower(), [])
            if 0 <= roi["x"]
            and 0 <= roi["y"]
            and 0 < roi["width"]
            and 0 < roi["height"]
            and roi["x"] + roi["width"] <= width
            and roi["y"] + roi["height"] <= height
        ]

    return find_regions


def open_page(page):
    st.session_state["pacs_page"] = page


def render_home(can_read_cases):
    st.title("흉부 영상 검토")

    if not can_read_cases:
        st.info("케이스 조회 권한이 없습니다.")
        return

    cases_col, viewer_col = st.columns(2)

    with cases_col:
        with st.container(border=True):
            st.subheader("케이스 관리")
            st.write("케이스를 검색하거나 상세 정보를 확인하세요.")
            st.button(
                "케이스 목록 보기",
                type="primary",
                width="stretch",
                on_click=open_page,
                args=("케이스",),
            )

    with viewer_col:
        with st.container(border=True):
            st.subheader("영상 뷰어")
            st.write("DICOM 영상을 확대하고 전후 화면을 비교하세요.")
            st.button(
                "영상 뷰어 열기",
                width="stretch",
                on_click=open_page,
                args=("뷰어",),
            )


def render_ui(user=None, *, store=None, find_regions=None):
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
        render_home(can_read_cases)
    elif page == "케이스":
        render_cases(can_create=can_create_cases, user=user, store=store)
    elif page == "뷰어":
        if demo_mode:
            lookup = find_regions
            if lookup is None:
                lookup = get_demo_region_lookup()
            render_viewer(find_regions=lookup)
        else:
            st.info("등록된 케이스의 영상 조회는 뷰어 연동 단계에서 제공됩니다.")


if __name__ == "__main__":
    st.set_page_config(
        page_title="Web PACS",
        page_icon="🩻",
        layout="wide",
    )
    render_ui()