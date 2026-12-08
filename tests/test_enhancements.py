"""The three stand-in enhancements, on their own."""

import numpy as np
from PIL import Image

from enhancement_runtime.enhancements.contrast import Contrast, ContrastParams
from enhancement_runtime.enhancements.straighten import Straighten, StraightenParams, estimate_angle
from enhancement_runtime.enhancements.white_balance import WhiteBalance, WhiteBalanceParams
from helpers import low_contrast, scene, tilted, tinted


def luma_range(img):
    arr = np.asarray(img.convert("L"))
    return float(np.percentile(arr, 1)), float(np.percentile(arr, 99))


def test_contrast_stretches_a_flat_photo():
    img = low_contrast(scene())
    before = luma_range(img)
    plan = Contrast().compute(img, ContrastParams())
    assert not plan.unchanged
    out = Contrast().apply(img, plan)
    lo, hi = luma_range(out)
    assert before[1] - before[0] < 80
    assert lo <= 8 and hi >= 247
    assert out.size == img.size


def test_contrast_leaves_a_full_range_photo_alone():
    plan = Contrast().compute(scene(), ContrastParams())
    assert plan.unchanged
    assert "spans" in plan.reason


def test_contrast_leaves_a_flat_colour_alone():
    plan = Contrast().compute(Image.new("RGB", (20, 20), (100, 100, 100)), ContrastParams())
    assert plan.unchanged
    assert "flat" in plan.reason


def test_contrast_tolerance_decides_what_counts_as_spanning():
    ramp = np.tile(np.linspace(20, 235, 200, dtype=np.float32), (10, 1))
    img = Image.fromarray(np.stack([ramp] * 3, axis=-1).astype(np.uint8), "RGB")
    assert not Contrast().compute(img, ContrastParams(tolerance=8)).unchanged
    assert Contrast().compute(img, ContrastParams(tolerance=40)).unchanged


def test_white_balance_removes_a_cast():
    img = tinted(scene())
    plan = WhiteBalance().compute(img, WhiteBalanceParams())
    assert not plan.unchanged
    out = np.asarray(WhiteBalance().apply(img, plan), dtype=np.float64).reshape(-1, 3).mean(axis=0)
    assert out.max() - out.min() < 4  # channel means now agree to within a few grey levels
    before = np.asarray(img, dtype=np.float64).reshape(-1, 3).mean(axis=0)
    assert before.max() - before.min() > 20


def test_white_balance_leaves_a_neutral_photo_alone():
    plan = WhiteBalance().compute(scene(), WhiteBalanceParams())
    assert plan.unchanged
    assert plan.details["cast"] < 0.03


def test_white_balance_threshold_is_respected():
    slight = tinted(scene(), gains=(1.02, 1.0, 0.99))
    assert WhiteBalance().compute(slight, WhiteBalanceParams(threshold=0.1)).unchanged
    assert not WhiteBalance().compute(slight, WhiteBalanceParams(threshold=0.001)).unchanged


def test_white_balance_gain_is_capped():
    plan = WhiteBalance().compute(tinted(scene(), gains=(1.0, 1.0, 0.1)), WhiteBalanceParams(max_gain=1.5))
    assert max(plan.details["gains"]) <= 1.5 + 1e-6
    assert min(plan.details["gains"]) >= 1 / 1.5 - 1e-6


def test_white_balance_black_photo_is_unchanged():
    assert WhiteBalance().compute(Image.new("RGB", (8, 8)), WhiteBalanceParams()).unchanged


def test_straighten_uses_a_given_angle():
    img = scene()
    plan = Straighten().compute(img, StraightenParams(angle_degrees=5.0))
    assert plan.details["source"] == "given" and plan.details["angle_degrees"] == 5.0
    out = Straighten().apply(img, plan)
    assert out.size == img.size
    assert out.tobytes() != img.tobytes()


def test_straighten_ignores_a_small_given_angle():
    plan = Straighten().compute(scene(), StraightenParams(angle_degrees=0.4))
    assert plan.unchanged


def test_straighten_estimates_the_tilt():
    for tilt in (4.0, -3.0):
        found = estimate_angle(tilted(scene(), tilt), 10.0)
        assert abs(found + tilt) <= 1.0, (tilt, found)


def test_straighten_estimate_on_a_level_photo_is_near_zero():
    assert abs(estimate_angle(scene(), 10.0)) <= 0.5
    plan = Straighten().compute(scene(), StraightenParams())
    assert plan.unchanged and plan.details["source"] == "estimated"


def test_straighten_end_to_end_levels_the_photo():
    img = tilted(scene(), 4.0)
    enh = Straighten()
    plan = enh.compute(img, StraightenParams())
    assert not plan.unchanged
    out = enh.apply(img, plan)
    assert abs(estimate_angle(out, 10.0)) <= 1.0
