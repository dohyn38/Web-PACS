import logging
import math
from pathlib import Path

import numpy as np
import streamlit as st


MODEL_NAME = "densenet121-res224-all"
LOGGER = logging.getLogger(__name__)


@st.cache_resource(show_spinner=False)
def load_model():
    """폐렴 소견 분석에 사용할 사전학습 모델을 불러온다."""
    import torchxrayvision as xrv

    cache_dir = Path(__file__).resolve().parent / "data" / "models"
    model = xrv.models.DenseNet(
        weights=MODEL_NAME,
        cache_dir=str(cache_dir),
    )
    return model.eval()


def predict_pneumonia(image):
    """흑백 X-ray 영상에서 폐렴 소견 모델 점수를 반환한다."""
    if image.ndim != 2 or image.dtype != np.uint8 or image.size == 0:
        raise ValueError("흑백 X-ray 영상을 선택하세요.")
    if image.min() == image.max():
        raise ValueError("밝기 차이가 있는 X-ray 영상을 선택하세요.")

    import torch
    import torchxrayvision as xrv

    # 밝기를 정규화하고 채널 차원을 추가한다.
    pixels = xrv.datasets.normalize(image, 255)[None, :, :]
    pixels = xrv.datasets.XRayCenterCrop()(pixels)
    pixels = xrv.datasets.XRayResizer(224)(pixels)

    # 모델 입력 형태를 (배치, 채널, 높이, 너비)로 맞춘다.
    pixels = np.ascontiguousarray(pixels, dtype=np.float32)
    tensor = torch.from_numpy(pixels).unsqueeze(0)

    model = load_model()
    with torch.inference_mode():
        outputs = model(tensor)
        pneumonia_index = model.pathologies.index("Pneumonia")
        score = float(outputs[0, pneumonia_index].item())

    if not math.isfinite(score) or not 0 <= score <= 1:
        raise RuntimeError("폐렴 소견 점수가 유효하지 않습니다.")

    return score


def render_xray_classification(image, image_key, exam_type):
    """X-ray 검사에 한해 분석 버튼과 모델 점수를 표시한다."""
    if str(exam_type).strip().lower() not in {"x-ray", "x선", "x-ray (흉부)"}:
        return

    # 영상을 바꿔도 다른 영상의 점수가 섞이지 않도록 키를 구분한다.
    result_key = f"pacs_ai_pneumonia_{image_key}"

    with st.expander("AI 폐렴 소견 분류", expanded=True):
        st.caption(
            "AI가 흉부 X-ray를 분석해 폐렴 관련 영상 소견을 0~1 사이의 점수로 표시합니다. "
            "점수가 높을수록 모델이 해당 소견을 더 강하게 감지한 것입니다. "
        )
        st.caption("임상 진단이 아니므로 점수는 교육용 참고 지표로만 사용하세요.")

        if st.button("AI로 폐렴 소견 분석", key=f"{result_key}_run"):
            st.session_state.pop(result_key, None)
            try:
                with st.spinner("X-ray를 분석하는 중입니다."):
                    st.session_state[result_key] = predict_pneumonia(image)
            except ValueError as error:
                st.warning(str(error))
            except Exception:
                LOGGER.exception("Chest X-ray inference failed")
                st.error("AI 분석을 실행하지 못했습니다. 패키지와 모델 가중치 설정을 확인해 주세요.")

        if result_key in st.session_state:
            score = st.session_state[result_key]
            st.metric("폐렴 소견 모델 점수", f"{score:.3f}")
            st.caption(f"TorchXRayVision · {MODEL_NAME}")