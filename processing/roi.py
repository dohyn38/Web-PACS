import numpy as np


def analyze_roi(image, roi):
    if (not isinstance(image, np.ndarray) or image.ndim != 2
            or image.dtype != np.uint8):
        raise ValueError("영상은 2차원 uint8 배열이어야 합니다.")

    keys = ("x", "y", "width", "height")
    if not isinstance(roi, dict) or any(k not in roi for k in keys):
        raise ValueError("ROI는 x, y, width, height를 가진 dict여야 합니다.")

    x, y, w, h = (int(roi[k]) for k in keys)
    height, width = image.shape
    if x < 0 or y < 0 or w <= 0 or h <= 0:
        raise ValueError("ROI 좌표와 크기가 올바르지 않습니다.")
    if x + w > width or y + h > height:
        raise ValueError("ROI가 영상 범위를 벗어났습니다.")

    patch = image[y:y + h, x:x + w]
    hist, _ = np.histogram(patch, bins=256, range=(0, 256))
    return {
        "mean": float(patch.mean()),
        "var": float(patch.var()),
        "histogram": hist.tolist(),
    }