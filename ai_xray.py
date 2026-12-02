from pathlib import Path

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