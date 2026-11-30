import numpy as np
import pytest

from processing.algorithms import get_algorithms, process_image
from processing.roi import analyze_roi


def make_img():
    rng = np.random.default_rng(0)
    return rng.integers(0, 256, size=(64, 64), dtype=np.uint8)


def test_get_algorithms_has_three_keys():
    algos = get_algorithms()
    assert set(algos) == {"clahe", "median", "otsu"}
    p = algos["median"]["params"]["kernel_size"]
    assert {"default", "min", "max", "step"} <= set(p)


@pytest.mark.parametrize("name,params", [
    ("clahe", {"clip_limit": 3.0, "tile_grid": 8}),
    ("median", {"kernel_size": 5}),
    ("otsu", {"blur": 5}),
])
def test_process_keeps_shape_dtype_and_original(name, params):
    img = make_img()
    before = img.copy()
    out = process_image(img, name, params)
    assert out.shape == img.shape
    assert out.dtype == np.uint8
    assert np.array_equal(img, before)


def test_otsu_outputs_only_0_and_255():
    out = process_image(make_img(), "otsu", {"blur": 5})
    assert set(np.unique(out)).issubset({0, 255})


def test_roi_changes_only_inside():
    img = make_img()
    roi = {"x": 10, "y": 10, "width": 20, "height": 20}
    out = process_image(img, "otsu", {"blur": 0}, roi=roi)
    mask = np.ones(img.shape, dtype=bool)
    mask[10:30, 10:30] = False
    assert np.array_equal(out[mask], img[mask])


def test_unknown_algorithm_raises():
    with pytest.raises(ValueError):
        process_image(make_img(), "nope", {})


def test_even_kernel_raises():
    with pytest.raises(ValueError):
        process_image(make_img(), "median", {"kernel_size": 4})


def test_roi_out_of_range_raises():
    with pytest.raises(ValueError):
        process_image(make_img(), "median", {"kernel_size": 3},
                      roi={"x": 60, "y": 60, "width": 20, "height": 20})


def test_analyze_roi_matches_numpy():
    img = make_img()
    r = analyze_roi(img, {"x": 10, "y": 10, "width": 20, "height": 20})
    patch = img[10:30, 10:30]
    assert r["mean"] == pytest.approx(float(patch.mean()))
    assert r["var"] == pytest.approx(float(patch.var()))
    assert sum(r["histogram"]) == 20 * 20


def test_analyze_roi_zero_size_raises():
    with pytest.raises(ValueError):
        analyze_roi(make_img(), {"x": 0, "y": 0, "width": 0, "height": 5})