import cv2
import numpy as np


ALGORITHMS = {
    "clahe": {
        "label": "CLAHE (대비 향상)",
        "params": {
            "clip_limit": {"label": "대비 제한", "default": 2.0,
                           "min": 1.0, "max": 10.0, "step": 0.5},
            "tile_grid": {"label": "타일 분할 수", "default": 8,
                          "min": 2, "max": 16, "step": 1},
        },
    },
    "median": {
        "label": "중간값 필터 (잡음 제거)",
        "params": {
            "kernel_size": {"label": "커널 크기(홀수)", "default": 5,
                            "min": 3, "max": 15, "step": 2},
        },
    },
    "otsu": {
        "label": "Otsu 이진화 (영역 분리)",
        "params": {
            "blur": {"label": "사전 블러(0 또는 홀수)", "default": 5,
                     "min": 0, "max": 15, "step": 1},
        },
    },
}


def get_algorithms():
    return {
        key: {
            "label": spec["label"],
            "params": {name: dict(p) for name, p in spec["params"].items()},
        }
        for key, spec in ALGORITHMS.items()
    }


def apply_clahe(img, clip_limit=2.0, tile_grid=8):
    if clip_limit <= 0:
        raise ValueError("대비 제한은 0보다 커야 합니다.")
    if int(tile_grid) < 1:
        raise ValueError("타일 분할 수는 1 이상이어야 합니다.")
    tile_grid = int(tile_grid)
    clahe = cv2.createCLAHE(clipLimit=float(clip_limit),
                            tileGridSize=(tile_grid, tile_grid))
    return clahe.apply(img.copy())


def apply_median(img, kernel_size=5):
    kernel_size = int(kernel_size)
    if kernel_size < 3 or kernel_size % 2 == 0:
        raise ValueError("커널 크기는 3 이상의 홀수여야 합니다.")
    return cv2.medianBlur(img.copy(), kernel_size)


def apply_otsu(img, blur=5):
    blur = int(blur)
    work = img.copy()
    if blur != 0:
        if blur < 3 or blur % 2 == 0:
            raise ValueError("사전 블러는 0 또는 3 이상의 홀수여야 합니다.")
        work = cv2.GaussianBlur(work, (blur, blur), 0)
    _, out = cv2.threshold(work, 0, 255,
                           cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return out


_FUNCS = {
    "clahe": apply_clahe,
    "median": apply_median,
    "otsu": apply_otsu,
}


def _check_image(image):
    if (not isinstance(image, np.ndarray) or image.ndim != 2
            or image.dtype != np.uint8):
        raise ValueError("영상은 2차원 uint8 배열이어야 합니다.")


def _check_roi(roi, height, width):
    keys = ("x", "y", "width", "height")
    if not isinstance(roi, dict) or any(k not in roi for k in keys):
        raise ValueError("ROI는 x, y, width, height를 가진 dict여야 합니다.")
    x, y, w, h = (roi[k] for k in keys)
    if x < 0 or y < 0 or w <= 0 or h <= 0:
        raise ValueError("ROI 좌표와 크기가 올바르지 않습니다.")
    if x + w > width or y + h > height:
        raise ValueError("ROI가 영상 범위를 벗어났습니다.")
    return x, y, w, h


def process_image(image, algorithm, params, roi=None):
    _check_image(image)
    if algorithm not in _FUNCS:
        raise ValueError(f"지원하지 않는 알고리즘입니다: {algorithm}")
    params = dict(params or {})
    allowed = ALGORITHMS[algorithm]["params"]
    for name in params:
        if name not in allowed:
            raise ValueError(f"알 수 없는 설정값입니다: {name}")
    func = _FUNCS[algorithm]

    if roi is None:
        return func(image, **params)

    x, y, w, h = _check_roi(roi, *image.shape)
    result = image.copy()
    result[y:y + h, x:x + w] = func(image[y:y + h, x:x + w], **params)
    return result