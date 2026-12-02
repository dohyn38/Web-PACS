import math
from pathlib import Path

import numpy as np
import streamlit as st


MODEL_NAME = "densenet121-res224-all"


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