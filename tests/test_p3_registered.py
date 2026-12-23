"""The registered P3 machinery on made-up numbers. No held-out result is computed."""
import numpy as np
import pytest
import torch

from descatter import meter as mt
from descatter import worlds as wd
from scripts import p3_meter as p3


def _rows(meter_err, flag=1.0, harmless=0.0):
    r = np.random.default_rng(0)
    out = []
    for f in wd.FAMILIES:
        def m(e, fl, h):
            return {"abs_err": (e * r.uniform(0.5, 1.5, 100)).tolist(), "spearman": 0.5,
                    "flag_big": [fl] * 30, "flag_harmless": [h] * 30, "fpr_s0": 0.05}
        out.append({"family": f, "n_big": 30, "n_harmless": 30, "methods": {
            "misfit": m(1.0, 0.5, 0.0), "constant": m(2.0, 0.0, 0.0),
            "meter": m(meter_err, flag, harmless)}})
    return out


@pytest.mark.parametrize("args,expect", [
    ((0.5,), "WORKS"), ((0.95,), "ALARM ONLY"), ((0.5, 0.6), "FAILS"),
    ((0.5, 1.0, 0.5), "FAILS")])
def test_verdict(args, expect):
    v = p3.verdict(_rows(*args), n_boot=200)
    assert v["verdict"] == expect and v["best_baseline"] == "misfit"


def _fake(n, fams, seed):
    g = torch.Generator().manual_seed(seed)
    fam = torch.tensor([p3.FAMS.index(f) for f in fams]).repeat(n)
    return {"x": torch.randn(len(fam), 8, mt.N_FEAT, generator=g),
            "err": 0.01 * torch.randn(len(fam), 8, mt.L, generator=g),
            "misfit": torch.rand(len(fam), 8, generator=g),
            "sd_claimed": torch.rand(len(fam), 8, generator=g),
            "family": fam, "level": torch.rand(len(fam), generator=g),
            "sign": torch.ones(len(fam))}


def test_fold_never_trains_on_the_held_out_families(monkeypatch):
    seen = []
    real = mt.fit_meter
    monkeypatch.setattr(mt, "fit_meter", lambda net, x, *a, **k: (seen.append(x), real(net, x, *a, **k))[1])
    tr = _fake(4, p3.FAMS, 0)
    tr["x"][:, 0, 0] = tr["family"].float()          # tag each bag with its family
    rows = p3.run_fold(tr, _fake(4, p3.FAMS[1:], 1), _fake(20, ("none",), 2), "axis", 1, (1,))
    held = {p3.FAMS.index(f) for f in wd.GROUPS["axis"]}
    assert [r["family"] for r in rows] == list(wd.GROUPS["axis"]) and len(seen) == 2
    for x in seen:
        assert not held & set(x[:, 0, 0].int().tolist())
        assert len(set(x[:, 0, 0].int().tolist())) == len(p3.FAMS) - 2
