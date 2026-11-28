REGISTER_PAGE = "환자 접수·케이스 등록"
VIEWER_PAGE = "영상처리·ROI 분석"
SEARCH_PAGE = "케이스 검색"

PAGE_ICONS = {
    "홈": ":material/home:",
    REGISTER_PAGE: ":material/add_box:",
    VIEWER_PAGE: ":material/center_focus_strong:",
    SEARCH_PAGE: ":material/search:",
}


STATUSES = {
    "received": ("접수", "blue"),
    "assigned": ("배정됨", "violet"),
    "in_review": ("검토 중", "orange"),
    "completed": ("완료", "green"),
}


def case_status_display(case):
    status = case.get("status") or "received"
    return STATUSES.get(status, (status, "gray"))
