import cv2

from processing.algorithms import get_algorithms, process_image
from processing.roi import analyze_roi


ALGORITHMS = get_algorithms()
ALGORITHM_LABELS = {key: spec["label"] for key, spec in ALGORITHMS.items()}


def compare_image(original, algorithm, parameters, roi):
    try:
        processed = (
            original if algorithm is None
            else process_image(original, algorithm, parameters, roi)
        )
        stats = analyze_roi(processed, roi) if roi is not None else {}
        return processed, stats
    except cv2.error as error:
        raise ValueError("영상처리를 적용할 수 없습니다. ROI 크기와 설정값을 확인하세요.") from error
