"""Unit tests for E1e Part B's new logic (request 09, task 1).

What is new relative to E1c and E1d, and so what needs testing:
- `local_minima`, which drives the free-a refit from EVERY local minimum of
  the profile, the grid ends included. E1d refitted only the best grid point
  and x1 found one wrong radius and three untested basins because of it;
- `classify_ridge`, the RETURNS / BROKEN / PARTIAL rule;
- `classify_arm_m`, E1d's classes at delta_crit = 45.8;
- `snr10`, E1c's formula.
"""

from __future__ import annotations

import pytest

from scripts.e1e_part_b import (CHI2_90, DELTA_CRIT, classify_arm_m,
                                classify_ridge, local_minima, snr10)


# --------------------------------------------------------------------------
# local_minima
# --------------------------------------------------------------------------
def test_single_well_has_one_minimum():
    assert local_minima([5.0, 3.0, 1.0, 3.0, 5.0]) == [2]


def test_both_ends_count_when_they_are_minima():
    """A monotone profile has its minimum at an end, and E1d would have
    refitted only the global best; the plan asks for ends to be included."""
    assert local_minima([1.0, 2.0, 3.0]) == [0]
    assert local_minima([3.0, 2.0, 1.0]) == [2]


def test_two_basins_are_both_found():
    """The x1 case: a second basin the old rule never refitted."""
    assert local_minima([9.0, 2.0, 7.0, 1.0, 8.0]) == [1, 3]


def test_a_flat_profile_does_not_report_every_point():
    """A ridge that has genuinely returned is flat; it must not produce one
    refit per lambda, which would be 15 refits of the same solution."""
    got = local_minima([1.0] * 6)
    assert got == [0], got


def test_degenerate_lengths():
    assert local_minima([]) == []
    assert local_minima([4.2]) == [0]


def test_every_reported_index_is_no_higher_than_its_neighbours():
    curve = [5.0, 4.0, 4.5, 2.0, 2.5, 2.4, 9.0]
    for i in local_minima(curve):
        if i > 0:
            assert curve[i] <= curve[i - 1]
        if i < len(curve) - 1:
            assert curve[i] <= curve[i + 1]


# --------------------------------------------------------------------------
# classify_ridge
# --------------------------------------------------------------------------
LAMS = [0.4, 0.5, 2 / 3, 0.75, 0.85, 0.9, 0.95, 1.0, 1.05, 1.1, 1.2,
        4 / 3, 1.5, 1.75, 2.0]


def test_returns_when_the_whole_inner_range_is_flat():
    """The ridge is back: every lambda in [2/3, 4/3] fits as well as the best."""
    d = [0.0 if 2 / 3 - 1e-9 <= L <= 4 / 3 + 1e-9 else 500.0 for L in LAMS]
    assert classify_ridge(LAMS, d, 3.5, 3.5) == "RETURNS"


def test_broken_when_only_the_centre_fits_and_the_radius_is_right():
    d = [0.0 if 0.9 <= L <= 1.1 else 500.0 for L in LAMS]
    assert classify_ridge(LAMS, d, 3.505, 3.5) == "BROKEN"


def test_not_broken_when_the_radius_is_wrong_even_if_the_profile_is_tight():
    """A tight profile around the wrong radius is PARTIAL, not BROKEN: this is
    E1d's lesson that 'identifiable' is not 'correct'."""
    d = [0.0 if 0.9 <= L <= 1.1 else 500.0 for L in LAMS]
    assert classify_ridge(LAMS, d, 3.5 * 1.05, 3.5) == "PARTIAL"


def test_partial_when_the_flat_region_spills_past_the_centre():
    d = [0.0 if 0.75 <= L <= 1.2 else 500.0 for L in LAMS]
    assert classify_ridge(LAMS, d, 3.5, 3.5) == "PARTIAL"


def test_the_tie_window_edge():
    """A lambda exactly at 2.706 counts as inside the interval, so a profile
    that only just reaches it outside [0.9, 1.1] is not BROKEN."""
    d = [CHI2_90 if L == 0.75 else (0.0 if 0.9 <= L <= 1.1 else 500.0) for L in LAMS]
    assert classify_ridge(LAMS, d, 3.5, 3.5) == "PARTIAL"


# --------------------------------------------------------------------------
# classify_arm_m and snr10
# --------------------------------------------------------------------------
@pytest.mark.parametrize("bias,delta,expect", [
    (0.05, 1e6, "ROBUST"),
    (-0.10, 1e6, "ROBUST"),
    (0.11, DELTA_CRIT, "FLAGGED"),
    (0.11, DELTA_CRIT - 0.1, "SILENT"),
    (-0.40, 1e3, "FLAGGED"),
])
def test_arm_m_classes(bias, delta, expect):
    assert classify_arm_m(bias, delta) == expect


def test_snr10_uses_the_smaller_of_the_two_shoulders():
    lams = [0.9, 1.0, 1.1]
    assert snr10(lams, [100.0, 0.0, 400.0]) == pytest.approx(
        295.0 * (CHI2_90 / 100.0) ** 0.5)


def test_snr10_is_none_without_the_shoulders():
    assert snr10([0.5, 1.0, 2.0], [1.0, 0.0, 1.0]) is None
