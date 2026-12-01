import csv
import math
from pathlib import Path

import streamlit as st

from case_ui import (
    render_case_registration,
    render_case_search,
)
from page_meta import PAGE_ICONS, REGISTER_PAGE, SEARCH_PAGE, VIEWER_PAGE
from styles import apply_styles
from viewer_ui import render_viewer


UI_ASSETS = Path(__file__).resolve().parent / "assets" / "ui"
CSV_PATH = Path(__file__).resolve().parent / "data" / "stage_2_train_labels.csv"

PAGE_DESCRIPTIONS = {
    REGISTER_PAGE: "환자를 접수하고 검사 케이스를 등록하세요.",
    VIEWER_PAGE: "DICOM을 열어 ROI를 지정하고 전후 영상을 비교하세요.",
    SEARCH_PAGE: "환자 ID로 검사 케이스와 검토 기록을 찾으세요.",
}


@st.cache_data(show_spinner=False)
def load_demo_regions(csv_data):
    reader = csv.DictReader(csv_data.decode("utf-8-sig").splitlines())
    fields = ("x", "y", "width", "height")
    if not {"patientId", "Target", *fields}.issubset(reader.fieldnames or []):
        raise ValueError("CSV에 필수 열이 없습니다.")

    regions = {}
    for row in reader:
        patient_id = (row["patientId"] or "").strip().lower()
        if not patient_id or (row["Target"] or "").strip() != "1":
            continue

        try:
            values = {field: float(row[field]) for field in fields}
            if not all(math.isfinite(v) for v in values.values()):
                continue
            roi = {field: int(round(v)) for field, v in values.items()}
        except (TypeError, ValueError):
            continue

        regions.setdefault(patient_id, []).append(roi)
    return regions


def get_demo_region_lookup():
    try:
        regions = load_demo_regions(CSV_PATH.read_bytes())
    except FileNotFoundError:
        st.caption("의심 영역을 보려면 data/stage_2_train_labels.csv를 넣으세요.")
        return None
    except (OSError, ValueError, csv.Error):
        st.warning("의심 영역 CSV를 읽을 수 없습니다.")
        return None

    def find_regions(dataset_id, width, height):
        return regions.get(dataset_id.strip().lower(), [])

    return find_regions


def open_page(page):
    st.session_state["pacs_page"] = page


def render_sidebar(pages, allowed_pages, active_page, user):
    with st.sidebar:
        st.markdown((UI_ASSETS / "brand.html").read_text(encoding="utf-8"), unsafe_allow_html=True)
        if user and user.get("email"):
            st.caption(user["email"])

        st.caption("작업 메뉴")
        for page in pages:
            st.button(
                page,
                icon=PAGE_ICONS[page],
                key=f"pacs_nav_{page}",
                disabled=page not in allowed_pages,
                type="primary" if page == active_page else "secondary",
                width="stretch",
                on_click=open_page,
                args=(page,),
            )


def render_home(pages, allowed_pages):
    home_html = (UI_ASSETS / "home.html").read_text(encoding="utf-8")
    home_icon = PAGE_ICONS["홈"].removeprefix(":material/").removesuffix(":")
    st.markdown(home_html.format(home_icon=home_icon), unsafe_allow_html=True)

    shortcuts = pages[1:]
    if not shortcuts:
        st.info("사용할 수 있는 메뉴가 없습니다.")
        return

    for index, (column, page) in enumerate(zip(st.columns(len(shortcuts)), shortcuts)):
        with column:
            with st.container(
                key=f"pacs_home_card_{index}",
                border=True,
                height=220,
                vertical_alignment="distribute",
            ):
                with st.container():
                    st.markdown(f"#### {PAGE_ICONS[page]} {page}")
                    st.write(PAGE_DESCRIPTIONS[page])

                st.button(
                    "열기",
                    icon=":material/arrow_forward:",
                    help=f"{page} 페이지 열기" if page in allowed_pages else "현재 역할에서 사용할 수 없습니다.",
                    disabled=page not in allowed_pages,
                    key=f"pacs_home_{page}",
                    width="stretch",
                    on_click=open_page,
                    args=(page,),
                )


def render_ui(user=None, *, store=None, find_regions=None):
    from core import roles
    from services import guard

    apply_styles()

    demo = user is None
    pages = ["홈", REGISTER_PAGE, VIEWER_PAGE, SEARCH_PAGE]
    allowed_pages = {"홈"}
    if demo or (guard.can(user, roles.CASE_CREATE) and guard.can(user, roles.IMAGE_REGISTER)):
        allowed_pages.add(REGISTER_PAGE)
    if demo or guard.can(user, roles.REVIEW_START):
        allowed_pages.add(VIEWER_PAGE)
    if demo or guard.can(user, roles.CASE_READ):
        allowed_pages.add(SEARCH_PAGE)

    page = st.session_state.get("pacs_page", "홈")
    if page not in allowed_pages:
        page = "홈"
        st.session_state["pacs_page"] = page

    render_sidebar(pages, allowed_pages, page, user)

    if page == "홈":
        render_home(pages, allowed_pages)
    elif page == REGISTER_PAGE:
        render_case_registration(user=user, store=store)
    elif page == VIEWER_PAGE:
        lookup = find_regions if find_regions is not None else get_demo_region_lookup()
        if demo:
            render_viewer(find_regions=lookup)
        elif store is not None:
            from connected_ui import render_connected_viewer

            st.title(f"{PAGE_ICONS[VIEWER_PAGE]} {VIEWER_PAGE}")
            render_connected_viewer(user, store, lookup)
    elif page == SEARCH_PAGE:
        render_case_search(user=user, store=store)


if __name__ == "__main__":
    st.set_page_config(page_title="Web PACS", layout="wide")
    render_ui()