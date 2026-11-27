import io
from pathlib import Path

import numpy as np
import pydicom
import streamlit as st


def read_display_image(data):
    dataset = pydicom.dcmread(io.BytesIO(data))
    pixels = dataset.pixel_array
    photometric = dataset.get("PhotometricInterpretation")

    if pixels.ndim != 2 or photometric not in {"MONOCHROME1", "MONOCHROME2"}:
        raise ValueError("한 장짜리 흑백 DICOM을 선택하세요.")

    display = pixels.astype(np.float32)
    display -= display.min()
    peak = display.max()
    if peak > 0:
        display *= 255 / peak
    if photometric == "MONOCHROME1":
        display = 255 - display

    return display.astype(np.uint8)


def load_display_image(data, error_message):
    try:
        return read_display_image(data)
    except (
        pydicom.errors.InvalidDicomError,
        AttributeError,
        ValueError,
        RuntimeError,
        NotImplementedError,
    ):
        st.error(error_message)
        return None


def draw_roi(image, roi):
    if roi is None:
        return image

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


def get_roi_viewport(roi, width, height):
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
        col_x, col_y, col_w, col_h = st.columns(4)
        x = col_x.number_input(
            "X", 0, width - 1, width // 4, key=f"roi_x_{image_key}"
        )
        y = col_y.number_input(
            "Y", 0, height - 1, height // 4, key=f"roi_y_{image_key}"
        )
        roi_width = col_w.number_input(
            "너비", 1, width, max(1, width // 4), key=f"roi_w_{image_key}"
        )
        roi_height = col_h.number_input(
            "높이", 1, height, max(1, height // 4), key=f"roi_h_{image_key}"
        )

        if x + roi_width > width or y + roi_height > height:
            st.warning("ROI가 영상 밖으로 나갑니다. 위치나 크기를 조절하세요.")
            return None

        return {"x": x, "y": y, "width": roi_width, "height": roi_height}


def render_dicom_upload(case_id):
    images = st.session_state.setdefault("pacs_demo_images", {})
    generations = st.session_state.setdefault("pacs_upload_generations", {})
    generation = generations.get(case_id, 0)
    upload_key = f"pacs_dicom_{case_id}_{generation}"

    def update_image():
        uploaded = st.session_state.get(upload_key)
        if uploaded is None:
            images.pop(case_id, None)
        else:
            images[case_id] = {
                "name": uploaded.name,
                "file_id": uploaded.file_id,
                "data": uploaded.getvalue(),
            }

    def remove_image():
        images.pop(case_id, None)
        generations[case_id] = generation + 1

    st.file_uploader(
        "DICOM 파일 업로드",
        type=["dcm"],
        key=upload_key,
        on_change=update_image,
    )

    image = images.get(case_id)
    if image is not None:
        st.text(f"현재 영상: {image['name']}")
        st.button(
            "이 케이스의 영상 제거",
            key=f"pacs_remove_dicom_{case_id}",
            on_click=remove_image,
        )

    return image


def render_comparison(original, processed, roi, viewport, *, result_label):
    if processed.shape != original.shape:
        st.warning("전후 비교에는 원본과 같은 크기의 영상이 필요합니다.")
        st.image(draw_roi(original, roi)[viewport], width="stretch", caption="원본")
        return

    before, after = st.columns(2)
    before.image(draw_roi(original, roi)[viewport], width="stretch", caption="원본")
    after.image(
        draw_roi(processed, roi)[viewport],
        width="stretch",
        caption=result_label,
    )


def render_viewer(find_regions=None):
    st.title("영상 뷰어")

    cases = st.session_state.get("pacs_demo_cases", [])
    if not cases:
        st.info("케이스 메뉴에서 케이스를 먼저 등록하세요.")
        return

    cases_by_id = {case["case_id"]: case for case in cases}
    selection_key = "pacs_viewer_case"
    pending_case = st.session_state.pop("pacs_viewer_pending_case", None)
    if pending_case in cases_by_id:
        st.session_state[selection_key] = pending_case

    case_id = st.selectbox("케이스 선택", list(cases_by_id), key=selection_key)
    st.caption(f"환자 ID · {cases_by_id[case_id]['patient_id']}")

    image = render_dicom_upload(case_id)
    if image is None:
        return

    original = load_display_image(
        image["data"], "원본 DICOM을 읽을 수 없습니다. 한 장짜리 흑백 DICOM을 선택하세요."
    )
    if original is None:
        return

    height, width = original.shape
    image_key = f"{case_id}_{image['file_id']}"
    region_key = f"pacs_region_{image_key}"
    zoom_key = f"pacs_zoom_{image_key}"
    x_key = f"pacs_view_x_{image_key}"
    y_key = f"pacs_view_y_{image_key}"

    def reset_view():
        st.session_state[region_key] = 0
        st.session_state[zoom_key] = 1.0
        st.session_state[x_key] = 50
        st.session_state[y_key] = 50

    st.button("전체 영상으로 돌아가기", on_click=reset_view)

    regions = []
    if find_regions is None:
        st.caption("CSV 의심 영역 조회 기능을 연결하면 목록이 표시됩니다.")
    else:
        dataset_id = Path(image["name"]).stem
        regions = find_regions(dataset_id, width, height)
        if not regions:
            st.info("이 영상에 연결된 CSV 의심 영역이 없습니다.")

    selected = 0
    if regions:
        selected = st.selectbox(
            "의심 영역 바로보기",
            options=range(len(regions) + 1),
            format_func=lambda index: (
                "선택 안 함" if index == 0 else f"의심 영역 {index}"
            ),
            key=region_key,
        )

    if selected:
        roi = regions[selected - 1]
        viewport, zoom = get_roi_viewport(roi, width, height)
    else:
        roi = render_manual_roi(width, height, image_key)
        zoom = st.slider("확대 배율", 1.0, 4.0, 1.0, 0.25, key=zoom_key)
        col_x, col_y = st.columns(2)
        x_position = col_x.slider(
            "좌우 위치", 0, 100, 50, key=x_key, disabled=zoom == 1.0
        )
        y_position = col_y.slider(
            "상하 위치", 0, 100, 50, key=y_key, disabled=zoom == 1.0
        )

        crop_width = max(1, round(width / zoom))
        crop_height = max(1, round(height / zoom))
        x = round((width - crop_width) * x_position / 100)
        y = round((height - crop_height) * y_position / 100)
        viewport = np.s_[y:y + crop_height, x:x + crop_width]

    compare = st.checkbox("전후 비교", key=f"pacs_compare_{image_key}")
    st.caption(f"{image['name']} · 원본 {width} × {height} · {zoom:.2f}배")

    if not compare:
        st.image(draw_roi(original, roi)[viewport], width="stretch")
        return

    comparison_file = st.file_uploader(
        "비교용 DICOM 파일 · 화면 테스트",
        type=["dcm"],
        key=f"pacs_comparison_{image_key}",
        help="같은 원본의 결과 영상을 사용하세요. 화면은 두 영상의 픽셀 좌표를 그대로 맞춥니다.",
    )
    if comparison_file is not None:
        processed = load_display_image(
            comparison_file.getvalue(), "비교용 DICOM을 읽을 수 없습니다."
        )
        if processed is None:
            st.image(draw_roi(original, roi)[viewport], width="stretch", caption="원본")
            return

        render_comparison(
            original, processed, roi, viewport, result_label="비교용 DICOM"
        )
        return

    brightness = st.slider(
        "미리보기 밝기", -80, 80, 30, key=f"pacs_brightness_{image_key}"
    )
    preview = np.clip(original.astype(np.int16) + brightness, 0, 255).astype(np.uint8)
    render_comparison(
        original, preview, roi, viewport, result_label="밝기 조절 미리보기"
    )