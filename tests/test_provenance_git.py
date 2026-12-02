"""`Run` must record git state at the start as well as at the end.

Request 05, amendment 4. E1d's main run started from 9fdff37 and exited with
HEAD at 7f16934, because two commits and a pull landed while it ran. The code
it executed was identical, but `run.json` named a commit the run never started
from, and a clean working tree hid that rather than revealing it.
"""

from __future__ import annotations

import json

from descatter import provenance as pv


def test_records_git_at_start_and_at_exit_in_that_order(tmp_path, monkeypatch):
    """Two separate captures, start first.

    `git_state` is replaced by a counter so the two calls are distinguishable
    without touching the real repository.
    """
    calls = []

    def fake_git_state():
        calls.append(len(calls))
        return {"commit": f"commit{len(calls) - 1}", "dirty": False}

    monkeypatch.setattr(pv, "git_state", fake_git_state)
    with pv.Run("testexp", "testrun", results_root=tmp_path):
        pass

    d = json.loads((tmp_path / "testexp" / "testrun" / "run.json").read_text())
    assert len(calls) == 2, "git state must be captured exactly twice"
    assert d["git_at_start"]["commit"] == "commit0", "start capture must be first"
    assert d["git"]["commit"] == "commit1", "exit capture must be second"


def test_flags_a_repo_that_moved_during_the_run(tmp_path, monkeypatch):
    """The E1d case: HEAD moves mid-run, so `git` is not the start commit."""
    seq = iter([{"commit": "9fdff37", "dirty": False},
                {"commit": "7f16934", "dirty": False}])
    monkeypatch.setattr(pv, "git_state", lambda: next(seq))
    with pv.Run("testexp", "moved", results_root=tmp_path):
        pass

    d = json.loads((tmp_path / "testexp" / "moved" / "run.json").read_text())
    assert d["git_moved_during_run"] is True
    assert d["git_at_start"]["commit"] == "9fdff37"


def test_quiet_when_nothing_moved(tmp_path, monkeypatch):
    """A negative control: the flag must not fire when the repo held still."""
    monkeypatch.setattr(pv, "git_state",
                        lambda: {"commit": "abc1234", "dirty": False})
    with pv.Run("testexp", "still", results_root=tmp_path):
        pass

    d = json.loads((tmp_path / "testexp" / "still" / "run.json").read_text())
    assert d["git_moved_during_run"] is False


def test_real_run_records_both_keys(tmp_path):
    """Against the real repository, both keys are present and well formed."""
    with pv.Run("testexp", "real", results_root=tmp_path):
        pass

    d = json.loads((tmp_path / "testexp" / "real" / "run.json").read_text())
    assert set(d) >= {"git", "git_at_start", "git_moved_during_run"}
    assert d["git_at_start"]["commit"] == d["git"]["commit"]
    assert d["git_moved_during_run"] is False
