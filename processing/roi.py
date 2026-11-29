import numpy as np
import pandas as pd


def analyze_roi(img, roi):
    x, y, w, h = roi["x"], roi["y"], roi["w"], roi["h"]
    H, W = img.shape
    if w <= 0 or h <= 0:
        raise ValueError("ROI 크기는 0보다 커야 합니다")
    if x < 0 or y < 0 or x + w > W or y + h > H:
        raise ValueError("ROI가 이미지 범위를 벗어났습니다")
    patch = img[y:y + h, x:x + w]
    hist, _ = np.histogram(patch, bins=256, range=(0, 256))
    return {
        "roi": roi,
        "mean": float(patch.mean()),
        "var": float(patch.var()),
        "hist": hist.tolist(),
        "patch": patch,
    }


def load_boxes(csv_path):
    df = pd.read_csv(csv_path)
    boxes = {}
    for _, row in df.iterrows():
        pid = row["patientId"]
        boxes.setdefault(pid, [])
        if row["Target"] == 1:
            boxes[pid].append({
                "x": int(row["x"]),
                "y": int(row["y"]),
                "w": int(row["width"]),
                "h": int(row["height"]),
            })
    return boxes