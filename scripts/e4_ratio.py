"""Predicted scatter ratio rho for the real-tissue test (GAP-Q1-S4, step 2).

The ideation design asks, before any tissue is opened, whether the two
microscopes should weight scatter differently from absorption:

    S = mean absorbance at 1770-1800 cm-1 (scatter), B = Amide I band area,
    rho = (S_qcl / S_ftir) / (B_qcl / B_ftir).

Instrument gain alone gives rho = 1. The design stops the path if the predicted
|rho - 1| stays below 0.15. Its step 2 wants radii 1-10 um and obscuration
0.2-0.5; the laser's illumination NA is unknown, so it is swept too. Same
tissue in both views, 14-band chemistry, wax, small amounts of material so that
the ratio of values is the slope.

    python -m scripts.e4_ratio
"""

from __future__ import annotations

import json

import numpy as np
import torch

from descatter import physics as ph
from descatter import twoview as tv
from descatter.provenance import Run

RADII = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0]
EPS = [0.2, 0.3, 0.4, 0.5, 0.55]
ILL = [0.1, 0.2, 0.3, 0.45, 0.6]
CONTRAST = [-0.04, 0.02, 0.06, 0.10]


def rho(nu, y):
    s = (nu >= 1770) & (nu <= 1800)
    w = (nu >= 1600) & (nu <= 1700)
    v, t = y[..., w], (nu[w] - nu[w][0]) / (nu[w][-1] - nu[w][0])
    area = (v - v[..., :1] - (v[..., -1:] - v[..., :1]) * t).mean(-1)
    ok = (area > 0).all(-1)                 # no band above its baseline: undefined
    r = (y[..., s].mean(-1)[:, 1] / y[..., s].mean(-1)[:, 0]) / (area[:, 1] / area[:, 0])
    return torch.where(ok, r, torch.nan)


def main():
    nu = ph.wavenumber_grid()
    phys = tv.TwoViewPhysics(nu)
    grid = [(a, c, e, i) for a in RADII for c in CONTRAST for e in EPS for i in ILL]
    st = torch.zeros(len(grid), tv.N_STATE, dtype=ph.DTYPE)
    g = torch.tensor(grid, dtype=ph.DTYPE)
    st[:, 0], st[:, 1], st[:, 2] = g[:, 0].log(), g[:, 1], np.log(0.02)
    with Run("e4", "ratio", config={"radii": RADII, "eps": EPS, "laser_na": ILL,
                                    "contrast": CONTRAST, "exploratory": True}) as run:
        r = rho(nu, phys(st, g[:, 2:])).reshape(len(RADII), len(CONTRAST), len(EPS), len(ILL))
        same = phys(st[:4], g[:4, 2:])
        assert torch.allclose(rho(nu, same[:, :1].expand(-1, 2, -1)), torch.ones(4, dtype=ph.DTYPE))
        (run.dir / "ratio.json").write_text(json.dumps(
            {"axes": ["radius", "contrast", "eps", "laser_na"], "rho": r.tolist()}) + "\n")
    for ci, c in enumerate(CONTRAST):
        print(f"contrast {c:+.2f}: rho min / median / max over eps and laser NA; share |rho-1|>=0.15")
        for ai, a in enumerate(RADII):
            v = r[ai, ci].flatten()
            f = v[v.isfinite()]
            if len(f):
                print(f"   a={a:4.1f}  {f.min():7.2f} {f.median():7.2f} {f.max():7.2f}   "
                      f"{((f - 1).abs() >= .15).double().mean():.2f}  ({len(f)}/{len(v)} defined)")
    print("by laser NA, eps 0.5, contrast 0.06:")
    for ai, a in enumerate(RADII):
        print(f"   a={a:4.1f} ", " ".join(f"{v:6.2f}" for v in r[ai, 2, 3]))


if __name__ == "__main__":
    main()
