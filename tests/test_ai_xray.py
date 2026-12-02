import os

import numpy as np
import pytest

from ai_xray import predict_pneumonia


@pytest.mark.parametrize(
    "image",
    [
        np.zeros((16, 16, 3), dtype=np.uint8),
        np.empty((0, 0), dtype=np.uint8),
        np.zeros((16, 16), dtype=np.uint8),
        np.arange(256, dtype=np.float32).reshape(16, 16),
    ],
    ids=["rgb", "empty", "constant", "wrong-dtype"],
)
def test_rejects_invalid_images(image):
    with pytest.raises(ValueError):
        predict_pneumonia(image)


@pytest.mark.skipif(
    os.getenv("PACS_TEST_AI_MODEL") != "1",
    reason="PACS_TEST_AI_MODEL=1로 설정하면 실제 모델 추론을 테스트합니다.",
)
def test_pretrained_model_returns_pneumonia_score():
    image = np.tile(np.arange(256, dtype=np.uint8), (256, 1))

    score = predict_pneumonia(image)

    assert isinstance(score, float)
    assert 0.0 <= score <= 1.0