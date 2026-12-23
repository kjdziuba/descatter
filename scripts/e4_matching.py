"""E4 design check 2: how well must the two pictures match?

`e4_information.py` assumed the FTIR and QCL pixels hold exactly the same
material. Real ones differ: pixel sizes (5.5 and 4.3 um), registration, and
perhaps the section. This frees the amount of material ``phi`` in the QCL view
relative to the FTIR one, under a Gaussian prior of the stated width, and
recomputes the Cramer-Rao SD of the radius with the optics unknown as well.
Same chemistry and radius in both views, so it is still the friendly case.
Exploratory; no verdict.

    python scripts/e4_matching.py
"""

from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import torch

from descatter import physics as ph
from descatter.provenance import Run
from scripts import e4_information as e4

PRIORS = [0.0, 0.01, 0.03, 0.10, 0.30, np.inf]
ILL = [0.1, 0.3, 0.45, 0.6]
VIEWS = ("ftir", "qcl")


def sd_radius(p, sigma, views, width, fit_optics):
    """SD(a) in %, with a free QCL/FTIR ratio of phi of prior SD ``width``."""
    free = e4.free_set(p, views, fit_optics)
    J = e4.jac(p, free, views, "bands") / sigma
    if width > 0:
        # d/d(ratio) acts on the QCL half only and equals phi * d/d(phi) there
        col = J[:, list(free).index(2)] * p[2]
        col = np.where(np.arange(len(col)) < len(col) // 2, 0.0, col)
        J = np.column_stack([J, col])
        if np.isfinite(width):
            J = np.vstack([J, np.r_[np.zeros(J.shape[1] - 1), 1.0 / width]])
    s = np.linalg.norm(J, axis=0)
    q, r = np.linalg.qr(J / s)
    inv = np.linalg.solve(r, np.eye(len(r)))
    return float(100 * np.sqrt((inv[0] ** 2).sum()) / s[0] / p[0])


def case(args):
    torch.set_num_threads(1)
    a, contrast, ill = args
    sigma = ph.sigma_for_radius(a)
    p = e4.truth(a, contrast, VIEWS, "bands")
    p[4] = ill
    p1 = e4.truth(a, contrast, ("ftir", "ftir"), "bands")
    return {"a": a, "contrast": contrast, "qcl_ill": ill,
            "ftir_twice": {k: sd_radius(p1, sigma, ("ftir", "ftir"), 0.0, fo)
                           for k, fo in (("known", False), ("free", True))},
            "two_views": {k: [sd_radius(p, sigma, VIEWS, w, fo) for w in PRIORS]
                          for k, fo in (("known", False), ("free", True))}}


def main():
    grid = [(a, c, i) for c in (0.06, -0.04) for a in (3.0, 4.0) for i in ILL]
    with Run("e4", "matching", config={"grid": grid, "phi_ratio_prior_sd": [str(w) for w in PRIORS],
                                       "chem": "bands", "exploratory": True}) as run:
        with ProcessPoolExecutor(4) as ex:
            recs = list(ex.map(case, grid))
        (run.dir / "matching.json").write_text(json.dumps(recs, indent=1) + "\n")
    print("SD(a) %, FTIR twice | two views at phi-ratio prior SD", PRIORS)
    for r in recs:
        for k in ("known", "free"):
            print(f"{r['contrast']:+.2f} a={r['a']} ill={r['qcl_ill']:.2f} optics {k:5s} "
                  f"{r['ftir_twice'][k]:6.2f} | " + " ".join(f"{v:6.2f}" for v in r["two_views"][k]))


if __name__ == "__main__":
    main()
