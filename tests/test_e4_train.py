"""The full settings end to end, shrunk: every arm, the timing exit, the stresses."""

import json

import pytest

from descatter import provenance
from scripts import e4_train as tr

TINY = dict(cfg=dict(d_model=32, layers=1, heads=2, d_ff=32, n_pc=20), batch=70, steps=130,
            pool=150, refresh=100, lr=1e-3, rebuild=0.1)


@pytest.fixture
def small(monkeypatch, tmp_path):
    monkeypatch.setattr(tr, "FULL", TINY)
    monkeypatch.setattr(provenance, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(tr.Path, "home", lambda: tmp_path)
    real = tr.pool
    monkeypatch.setattr(tr, "pool", lambda p, n, *a, **k: real(p, min(n, 150), *a, **k))

    def go(*args):
        monkeypatch.setattr("sys.argv", ["x", "--run-id", "t", *args])
        tr.main()
        return tmp_path / "results/e4/t"
    return go


def test_timing_stops_early_and_reports(small):
    d = small("--timing")
    t = json.loads((d / "run.json").read_text())["notes"]["timing"]
    assert 0 < t["steps_that_fit"] <= TINY["steps"] and not (d / "metrics.json").exists()


@pytest.mark.parametrize("arm,n", [("two", 6), ("twice", 2), ("shuffled", 2)])
def test_every_arm_finishes(small, arm, n):
    m = json.loads((small("--arm", arm, "--steps", "20") / "metrics.json").read_text())
    assert m["arm"] == arm and m["steps"] == 20 and len(m["final"]) == n
