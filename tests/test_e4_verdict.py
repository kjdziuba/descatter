import pytest

from scripts.e4_verdict import ERR, GATES, verdict


def _m(two, twice=5.0, shuffled=6.0, cover=0.9, stress=3.0):
    def run(e, **kw):
        return {"clean": {ERR: e, "coverage90_radius": cover}, **kw}
    return {"two": [run(t, **{g: {ERR: stress} for g in GATES}) for t in two],
            "twice": [run(twice, size_spread={ERR: 5.0})] * 3, "shuffled": [run(shuffled)] * 3}


@pytest.mark.parametrize("kw,want", [
    (dict(two=[3.0, 3.4, 3.5]), "PASS"), (dict(two=[3.0, 3.0, 3.6]), "MIXED"),
    (dict(two=[3.0, 3.0, 4.6]), "FAIL"), (dict(two=[3.0] * 3, cover=0.8), "MIXED"),
    (dict(two=[3.0] * 3, shuffled=4.0), "INVALID")])
def test_classes(kw, want):
    assert verdict(_m(**kw))["verdict"] == want


def test_a_stress_failure_stops_stage_b_but_not_the_verdict():
    r = verdict(_m([3.0] * 3, stress=4.6))
    assert r["verdict"] == "PASS" and set(r["stage_b_stopped_by"]) == set(GATES)
