import io

import numpy as np
import pydicom
import streamlit as st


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
        "DICOM 파일 업로드",
        type=["dcm"],
        key=f"pacs_dicom_{case_id}",
    )
    if uploaded is None:
        return

    try:
        dataset = pydicom.dcmread(io.BytesIO(uploaded.getvalue()))
        pixels = dataset.pixel_array
    except (pydicom.errors.InvalidDicomError, AttributeError, ValueError, RuntimeError, NotImplementedError):
        st.error("이 DICOM의 픽셀을 읽을 수 없습니다. 다른 샘플 파일을 선택하세요.")
        return

    if pixels.ndim != 2 or dataset.PhotometricInterpretation not in {
        "MONOCHROME1",
        "MONOCHROME2",
    }:
        st.warning("현재는 한 장짜리 흑백 DICOM을 지원합니다.")
        return

    # 화면 표시용 복사본만 0~255 범위로 변환한다.
    display = pixels.astype(np.float32)
    display -= display.min()
    peak = display.max()
    if peak > 0:
        display *= 255 / peak
    if dataset.PhotometricInterpretation == "MONOCHROME1":
        display = 255 - display

    height, width = pixels.shape
    st.image(
        display.astype(np.uint8),
        caption=f"{uploaded.name} · {width} × {height}",
    )