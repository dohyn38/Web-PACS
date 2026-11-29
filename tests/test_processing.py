import numpy as np
import pytest

from processing.algorithms import apply_clahe, apply_median, apply_otsu
from processing.roi import analyze_roi


def make_img():
    rng = np.random.default_rng(0)
    return rng.integers(0, 256, size=(64, 64), dtype=np.uint8)


def test_clahe_keeps_shape_and_original():
    img = make_img()
    before = img.copy()
    out = apply_clahe(img)
    assert out.shape == img.shape
    assert out.dtype == np.uint8
    assert np.array_equal(img, before)


def test_median_keeps_original():
    img = make_img()
    before = img.copy()
    apply_median(img, ksize=5)
    assert np.array_equal(img, before)


def test_median_even_kernel_raises():
    with pytest.raises(ValueError):
        apply_median(make_img(), ksize=4)


def test_otsu_outputs_only_0_and_255():
    out, thresh = apply_otsu(make_img(), blur=5)
    assert set(np.unique(out)).issubset({0, 255})


def test_roi_stats_match_numpy():
    img = make_img()
    r = analyze_roi(img, {"x": 10, "y": 10, "w": 20, "h": 20})
    patch = img[10:30, 10:30]
    assert r["mean"] == pytest.approx(float(patch.mean()))
    assert sum(r["hist"]) == 20 * 20


def test_roi_out_of_range_raises():
    with pytest.raises(ValueError):
        analyze_roi(make_img(), {"x": 60, "y": 60, "w": 20, "h": 20})


def test_roi_zero_size_raises():
    with pytest.raises(ValueError):
        analyze_roi(make_img(), {"x": 0, "y": 0, "w": 0, "h": 5})