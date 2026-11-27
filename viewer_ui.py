import io

import numpy as np
import pydicom
import streamlit as st


def draw_roi(image, roi):
    marked = np.repeat(image[..., None], 3, axis=2)
    x, y = roi["x"], roi["y"]
    right = x + roi["width"]
    bottom = y + roi["height"]
    thickness = min(2, roi["width"], roi["height"])
    color = (45, 212, 191)

    marked[y:y + thickness, x:right] = color
    marked[bottom - thickness:bottom, x:right] = color
    marked[y:bottom, x:x + thickness] = color
    marked[y:bottom, right - thickness:right] = color
    return marked


def get_demo_regions(width, height):
    # 목록 선택과 자동 확대를 확인할 임시 좌표.
    return [
        {
            "x": width // 5,
            "y": height // 4,
            "width": max(1, width // 5),
            "height": max(1, height // 4),
        },
        {
            "x": width // 2,
            "y": height // 2,
            "width": max(1, width // 4),
            "height": max(1, height // 5),
        },
    ]


def get_roi_viewport(roi, width, height):
    # ROI 주변에 여백을 두고 원본과 같은 비율로 자른다.
    zoom = max(
        1.0,
        min(4.0, width / (roi["width"] * 1.3), height / (roi["height"] * 1.3)),
    )
    crop_width = max(1, round(width / zoom))
    crop_height = max(1, round(height / zoom))

    center_x = roi["x"] + roi["width"] / 2
    center_y = roi["y"] + roi["height"] / 2
    x = min(max(0, round(center_x - crop_width / 2)), width - crop_width)
    y = min(max(0, round(center_y - crop_height / 2)), height - crop_height)

    return np.s_[y:y + crop_height, x:x + crop_width], zoom


def render_manual_roi(width, height, image_key):
    with st.expander("ROI 설정"):
        if not st.checkbox("ROI 표시", key=f"pacs_show_roi_{image_key}"):
            return None

        st.caption("원본 영상의 왼쪽 위가 (0, 0)입니다. 단위는 픽셀입니다.")
        position_x, position_y, size_x, size_y = st.columns(4)
        x = position_x.number_input(
            "X", 0, width - 1, width // 4, key=f"roi_x_{image_key}"
        )
        y = position_y.number_input(
            "Y", 0, height - 1, height // 4, key=f"roi_y_{image_key}"
        )
        roi_width = size_x.number_input(
            "너비", 1, width, max(1, width // 4), key=f"roi_w_{image_key}"
        )
        roi_height = size_y.number_input(
            "높이", 1, height, max(1, height // 4), key=f"roi_h_{image_key}"
        )

        if x + roi_width > width or y + roi_height > height:
            st.warning("ROI가 영상 밖으로 나갑니다. 위치나 크기를 조절하세요.")
            return None

        return {"x": x, "y": y, "width": roi_width, "height": roi_height}


def render_viewer():
    st.title("영상 뷰어")

    cases = st.session_state.get("pacs_demo_cases", [])
    if not cases:
        st.info("케이스 메뉴에서 케이스를 먼저 등록하세요.")
        return

    cases_by_id = {case["case_id"]: case for case in cases}
    case_id = st.selectbox("케이스 선택", list(cases_by_id))
    st.caption(f"환자 ID · {cases_by_id[case_id]['patient_id']}")

    uploaded = st.file_uploader(
        "DICOM 파일 업로드", type=["dcm"], key=f"pacs_dicom_{case_id}"
    )
    if uploaded is None:
        return

    try:
        dataset = pydicom.dcmread(io.BytesIO(uploaded.getvalue()))
        pixels = dataset.pixel_array
    except (
        pydicom.errors.InvalidDicomError,
        AttributeError,
        ValueError,
        RuntimeError,
        NotImplementedError,
    ):
        st.error("이 DICOM의 픽셀을 읽을 수 없습니다.")
        return

    photometric = dataset.get("PhotometricInterpretation")
    if pixels.ndim != 2 or photometric not in {"MONOCHROME1", "MONOCHROME2"}:
        st.warning("현재는 한 장짜리 흑백 DICOM을 지원합니다.")
        return

    display = pixels.astype(np.float32)
    display -= display.min()
    peak = display.max()
    if peak > 0:
        display *= 255 / peak
    if photometric == "MONOCHROME1":
        display = 255 - display

    original = display.astype(np.uint8)
    height, width = original.shape
    image_key = f"{case_id}_{uploaded.file_id}"

    region_key = f"pacs_region_{image_key}"
    zoom_key = f"pacs_zoom_{image_key}"
    x_key = f"pacs_view_x_{image_key}"
    y_key = f"pacs_view_y_{image_key}"

    def reset_view():
        st.session_state[region_key] = 0
        st.session_state[zoom_key] = 1.0
        st.session_state[x_key] = 50
        st.session_state[y_key] = 50

    regions = get_demo_regions(width, height)
    st.button("전체 영상으로 돌아가기", on_click=reset_view)
    selected = st.selectbox(
        "의심 영역 바로보기 · 테스트 좌표",
        options=list(range(len(regions) + 1)),
        format_func=lambda index: "선택 안 함" if index == 0 else f"테스트 영역 {index}",
        key=region_key,
    )

    if selected:
        roi = regions[selected - 1]
        viewport, zoom = get_roi_viewport(roi, width, height)
    else:
        roi = render_manual_roi(width, height, image_key)
        zoom = st.slider("확대 배율", 1.0, 4.0, 1.0, 0.25, key=zoom_key)

        x_controls, y_controls = st.columns(2)
        x_position = x_controls.slider(
            "좌우 위치", 0, 100, 50, key=x_key, disabled=zoom == 1.0
        )
        y_position = y_controls.slider(
            "상하 위치", 0, 100, 50, key=y_key, disabled=zoom == 1.0
        )

        crop_width = max(1, round(width / zoom))
        crop_height = max(1, round(height / zoom))
        x = round((width - crop_width) * x_position / 100)
        y = round((height - crop_height) * y_position / 100)
        viewport = np.s_[y:y + crop_height, x:x + crop_width]

    compare = st.checkbox("전후 비교", key=f"pacs_compare_{image_key}")
    st.caption(f"{uploaded.name} · 원본 {width} × {height} · {zoom:.2f}배")

    original_view = draw_roi(original, roi) if roi is not None else original
    if not compare:
        st.image(original_view[viewport], width="stretch")
        return

    brightness = st.slider(
        "미리보기 밝기", -80, 80, 30, key=f"pacs_brightness_{image_key}"
    )
    preview = np.clip(original.astype(np.int16) + brightness, 0, 255)
    preview = preview.astype(np.uint8)
    preview_view = draw_roi(preview, roi) if roi is not None else preview

    before, after = st.columns(2)
    before.image(original_view[viewport], width="stretch", caption="원본")
    after.image(
        preview_view[viewport], width="stretch", caption="밝기 조절 미리보기"
    )