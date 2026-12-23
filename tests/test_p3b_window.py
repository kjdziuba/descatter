"""P3b's fit and statistic, on the correct model and on Part E's committed results."""
import numpy as np
import pytest

from scripts import p3b_window as w


@pytest.mark.parametrize("arm,a,bias,delta", [
    ("eps-0.10", 4.0, -13.4, 5.8), ("g0", 3.0, -25.5, 35.0)])
def test_reproduces_part_e(arm, a, bias, delta):
    r = w.case((arm, a, 2, 1, False, a))
    assert abs(100 * r["noise_free_b_A"] - bias) < 0.1
    assert abs(r["noise_free_delta_A"] - delta) < 0.1


def _row(arm, a, z_shift, b=0.2, n=300, seed=0, high=False):
    r = np.random.default_rng(seed)
    return {"arm": arm, "a_um": a, "high_bands": high, "noise_free_b_A": b,
            "noise_free_b_AB": 0.0, "noise_free_delta_A": 5.0,
            "b_A": [b] * n, "b_AB": [0.0] * n, "chi2_A": r.chisquare(357, n).tolist(),
            "chi2_AB": r.chisquare(760, n).tolist(),
            "z_B": (r.standard_normal((n, 6)) * 3 + z_shift).tolist()}


@pytest.mark.parametrize("shift,fires", [(30.0, True), (0.0, False)])
def test_criteria(shift, fires):
    null = [_row("correct", a, 0, 0.0, 1000, 9) for a in w.RADII]
    rows = [_row("correct", a, 0, 0.0, 1000, 5) for a in w.RADII]
    rows += [_row("correct", a, 0, 0.0, 1000, 6, True) for a in w.RADII]
    rows += [_row("cone", a, shift, seed=7) for a in w.RADII]
    v = w.summarise(rows, null)
    assert v["silent_arms"] == ["cone"] and v["P1"] is fires and v["P3"]
    assert 0.02 < v["P2_worst_false_alarm"] < 0.09
