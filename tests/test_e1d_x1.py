"""The x1 outcome rule must say what docs/EXPERIMENTS.md -> x1 says it says.

Request 06, task 1: "Done when committed with a unit test that SWITCH, TIE,
STAY and INCONCLUSIVE come out as the plan defines them."

The rule, verbatim from the plan, with chi2_2 the lowest chi^2 of the
second-basin refits and delta the lower of E1d's stored delta and the
reproduction refit:

- SWITCH: chi2_2 < delta - 2.706.
- TIE: within +/- 2.706.
- STAY: chi2_2 > delta + 2.706, AND the second lambda's re-solved chi^2 is
  <= 1.001 x its stored value. If that check fails: INCONCLUSIVE.
- A failed reproduction control makes the case INCONCLUSIVE, except for a
  SWITCH, which is a better fit whatever the control says.
"""

from __future__ import annotations

import pytest

from scripts.e1d_x1_second_basin import TIE, classify, on_bounds

# a second lambda that re-solves to its stored value, so the basin was reached
REACHED = dict(resolved_second=1000.0, stored_second=1000.0)
# one that re-solves far above it, so it was not
MISSED = dict(resolved_second=1200.0, stored_second=1000.0)


def test_switch_when_the_second_basin_is_better():
    assert classify(chi2_second=900.0, delta=1000.0, reproduction_ok=True,
                    **REACHED) == "SWITCH"


def test_switch_needs_more_than_the_tie_window():
    """Just inside the window is a TIE, just outside it is a SWITCH."""
    assert classify(chi2_second=1000.0 - TIE + 0.01, delta=1000.0,
                    reproduction_ok=True, **REACHED) == "TIE"
    assert classify(chi2_second=1000.0 - TIE - 0.01, delta=1000.0,
                    reproduction_ok=True, **REACHED) == "SWITCH"


def test_tie_on_either_side_of_delta():
    for c in (1000.0, 1000.0 + TIE - 0.01, 1000.0 - TIE + 0.01):
        assert classify(chi2_second=c, delta=1000.0, reproduction_ok=True,
                        **REACHED) == "TIE"


def test_stay_when_worse_and_the_basin_was_reached():
    assert classify(chi2_second=1100.0, delta=1000.0, reproduction_ok=True,
                    **REACHED) == "STAY"


def test_stay_slack_admits_just_inside_and_rejects_just_outside():
    """The 0.1 % slack, tested either side rather than exactly on it.

    Exact equality is not tested because it is not well defined in binary
    floating point: `1.001 * 1000.0` is 1000.9999999999999, so a re-solve of
    exactly 1001.0 falls outside by 1.1e-13. That is meaningless on this data,
    where chi^2 runs 1e4-5e5 and 0.1 % is 10-500 units, and tightening the
    registered rule to paper over it would be changing the rule.
    """
    assert classify(chi2_second=1100.0, delta=1000.0, reproduction_ok=True,
                    resolved_second=1000.9, stored_second=1000.0) == "STAY"
    assert classify(chi2_second=1100.0, delta=1000.0, reproduction_ok=True,
                    resolved_second=1001.1, stored_second=1000.0) == "INCONCLUSIVE"


def test_inconclusive_when_the_basin_was_not_reached():
    """Worse chi^2 means nothing if the re-solve never got into the basin."""
    assert classify(chi2_second=1100.0, delta=1000.0, reproduction_ok=True,
                    **MISSED) == "INCONCLUSIVE"


def test_failed_reproduction_makes_it_inconclusive():
    for chi2 in (1100.0, 1000.0):          # a STAY and a TIE
        assert classify(chi2_second=chi2, delta=1000.0, reproduction_ok=False,
                        **REACHED) == "INCONCLUSIVE"


def test_a_switch_survives_a_failed_reproduction():
    """The plan's exception: a better fit is a better fit."""
    assert classify(chi2_second=900.0, delta=1000.0, reproduction_ok=False,
                    **REACHED) == "SWITCH"


def test_a_switch_survives_an_unreached_second_lambda():
    """The basin check only gates STAY; finding a better fit proves arrival."""
    assert classify(chi2_second=900.0, delta=1000.0, reproduction_ok=True,
                    **MISSED) == "SWITCH"


@pytest.mark.parametrize("value,expect", [
    (1.30, "lo"), (1.60, "hi"), (1.45, None), (1.3000000001, "lo")])
def test_on_bounds_detects_each_end(value, expect):
    got = on_bounds({"n_inf": value}, {"n_inf": (1.3, 1.6)})
    assert got.get("n_inf") == expect


def test_on_bounds_reports_every_parameter_including_baselines():
    bounds = {"a_um": (0.25, 8.0), "baseline_offset": (-0.5, 0.5),
              "baseline_slope": (-1.0, 1.0)}
    got = on_bounds({"a_um": 8.0, "baseline_offset": -0.5,
                     "baseline_slope": 0.0}, bounds)
    assert got == {"a_um": "hi", "baseline_offset": "lo"}
