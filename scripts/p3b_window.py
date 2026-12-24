"""P3b: does the 1800-2700 cm^-1 window expose a wrong aperture that a fingerprint
fit hides? (docs/EXPERIMENTS.md, "P3b"; from the ideation run's GAP-Q1-S1.)

Data at G1 (NA 0.5, eps 0.5) in wax; the fit assumes some other aperture.
View A is 950-1800 cm^-1 without the wax bands, view B is 1800-2700 cm^-1 without
CO2, reduced to six noise-whitened Legendre coefficients.

    python -m scripts.p3b_window check             # correct model and a planted 7 % radius
    python -m scripts.p3b_window run --run-id main # refuses until P3b is APPROVED
"""

from __future__ import annotations

import argparse
import json
import time
from functools import lru_cache
from pathlib import Path

import numpy as np
import torch
import torch.multiprocessing as mp

from descatter import aperture as ap
from descatter import fastmie as fm
from descatter import physics as ph
from descatter.provenance import REPO_ROOT, Run

D = torch.float64
N_M, DELTA = 1.44, 0.06
RADII = (3.0, 3.5, 4.0)
STEP = 1.928973
NU_A = ph.wavenumber_grid()
NU_A = NU_A[(NU_A < 1340) | (NU_A > 1490)]
NU_B = torch.arange(1800 + STEP, 2700, STEP, dtype=D)
NU_B = NU_B[(NU_B < 2280) | (NU_B > 2400)]
DELTA_CRIT = 45.8                       # Part C's in-window misfit rule
#: parameters of E1e's fit
PARAMS = ("f_beta", "a_um", "n_inf", "phi", "amplitude", "offset", "slope")
LO = torch.tensor([0.0, 0.5, 1.30, 0.05, 0.13, -0.5, -1.0], dtype=D)
HI = torch.tensor([1.0, 9.0, 1.60, 0.30, 4.0, 0.5, 1.0], dtype=D)
#: fit aperture (NA, eps); None ignores the aperture, eps None is an axial cone
ARMS = {
    "correct": (0.50, 0.50), "ignored": None, "cone": (0.50, None), "g0": (0.62, 0.30),
    "eps-0.15": (0.50, 0.35), "eps-0.10": (0.50, 0.40), "eps-0.05": (0.50, 0.45),
    "eps+0.05": (0.50, 0.55), "eps+0.10": (0.50, 0.60), "eps+0.15": (0.50, 0.65),
    "na-0.05": (0.45, 0.50), "na+0.05": (0.55, 0.50),
}
HIGH_BANDS = ((2850.0, 30.0, 0.030), (2872.0, 30.0, 0.020), (2925.0, 35.0, 0.045),
              (2958.0, 30.0, 0.030), (3080.0, 80.0, 0.012), (3290.0, 280.0, 0.060))


@lru_cache(maxsize=None)
def kernel(geom):
    if geom is None:
        return None
    na, eps = geom
    if eps is None:
        _, to = ap.annulus_angles(na, 0.0, N_M)
        pre = ap.AperturePrecompute(0.0, to, mu_lo=float(np.cos(to)),
                                    kernel=lambda psi: ap.kernel_cone(psi, to))
        pre.mean_cos = 1.0
    else:
        pre = ap.AperturePrecompute(*ap.annulus_angles(na, eps, N_M))
    return fm.CollectionKernel(pre)


def model(p: torch.Tensor, nu: torch.Tensor, geom, high: bool = False) -> torch.Tensor:
    """(n, channels) apparent absorbance for (n, 7) parameters, exact Mie in wax."""
    if len(p) > 400:                     # memory: 1,000 draws x 7 derivatives at once
        return torch.cat([model(q, nu, geom, high) for q in p.split(400)])
    bands = [(b[0], b[1], b[2]) for b in ph.FIXED_BANDS] + (list(HIGH_BANDS) if high else [])
    s = ph.AMIDE_I_PEAK_K * ph.BETA_SCALE
    c = torch.tensor([b[0] for b in bands] + [ph.ALPHA_BAND[0], ph.BETA_MAJOR[0],
                                              ph.BETA_MINOR[0]], dtype=D)
    w = torch.tensor([b[1] for b in bands] + [ph.ALPHA_BAND[1], ph.BETA_MAJOR[1],
                                              ph.BETA_MINOR[1]], dtype=D)
    fb = p[:, :1]
    peaks = p[:, 4:5] * torch.cat([torch.tensor([b[2] for b in bands], dtype=D).expand(
        len(p), -1), (1 - fb) * ph.AMIDE_I_PEAK_K, fb * s, fb * s * ph.BETA_MINOR_RATIO], 1)
    g, d = w[:, None] / 2, c[:, None] - nu
    k, dn = peaks @ (g**2 / (d**2 + g**2)), peaks @ (g * d / (d**2 + g**2))
    m = (torch.complex(p[:, 2:3] + dn, -k) / N_M).reshape(-1)
    x = (2 * torch.pi * ph.UM_TO_CM * N_M * p[:, 1:2] * nu).reshape(-1)
    ker = kernel(geom)
    q = fm.q_app(x, m, ker).reshape(len(p), -1)
    trans = (1 - p[:, 3:4] / (ker.mean_cos if ker else 1.0) * q).clamp_min(1e-9)
    return -torch.log10(trans) + p[:, 5:6] + p[:, 6:7] * (nu - NU_A.mean()) / 1000.0


def fit(y, nu, geom, sigma, p0, iters=40, high=False):
    """Batched, bounded Levenberg-Marquardt on the residual vector. One start each."""
    span = HI - LO
    p, lam = p0.clone().clamp(LO + 1e-9 * span, HI - 1e-9 * span), torch.full((len(p0),), 1e-3, dtype=D)
    f = lambda q: (y - model(q, nu, geom, high)) / sigma
    r = f(p)
    c = r.pow(2).sum(1)
    h = 1e-5
    for _ in range(iters):
        up = p + h * span <= HI
        sg = torch.where(up, 1.0, -1.0)
        q = (p[:, None] + torch.diag_embed(sg * h * span)).reshape(-1, 7)
        yy = y[:, None].expand(-1, 7, -1).reshape(-1, y.shape[1])
        J = (((yy - model(q, nu, geom, high)) / sigma).view(len(p), 7, -1) - r[:, None]) \
            / (sg * h)[..., None]                                    # scaled by the spans
        A, g = J @ J.transpose(1, 2), (J @ r[..., None])
        # drop directions that push further into a bound they already sit on
        at = ((p <= LO + 1e-7 * span) & (g[..., 0] > 0)) | ((p >= HI - 1e-7 * span) & (g[..., 0] < 0))
        A = A.masked_fill(at[..., None] | at[:, None], 0.0)
        g = g.masked_fill(at[..., None], 0.0)
        diag = torch.diagonal(A, dim1=1, dim2=2)
        A = A + torch.diag_embed(lam[:, None] * diag + 1e-12 * diag.amax(1, True) + at.double())
        new = (p - torch.linalg.solve(A, g)[..., 0] * span).clamp(LO, HI)
        rn = f(new)
        cn = rn.pow(2).sum(1)
        ok = cn < c
        done = bool(((c - cn).abs()[ok] < 1e-7 * (1 + c[ok])).all()) and bool(ok.any() or (lam > 1e6).all())
        p, r = torch.where(ok[:, None], new, p), torch.where(ok[:, None], rn, r)
        c = torch.where(ok, cn, c)
        lam = torch.where(ok, lam / 5, lam * 8).clamp(1e-10, 1e8)
        if done:
            break
    return p, c


def legendre(nu):
    """Six orthonormal smooth modes on view B, so whitened noise has unit variance."""
    t = 2 * (nu - nu[0]) / (nu[-1] - nu[0]) - 1
    V = np.polynomial.legendre.legvander(t.numpy(), 5)
    return torch.as_tensor(np.linalg.qr(V)[0])


BASIS = legendre(NU_B)
NU_AB = torch.cat([NU_A, NU_B])


def starts(a, rng, n):
    ratio = torch.tensor(rng.uniform(0.6, 1.5, n))
    p = torch.tensor([0.1, a, N_M + DELTA, 0.2, 1.0, 0.0, 0.0], dtype=D).repeat(n, 1)
    p[1:, 1] *= ratio[1:]
    p[1:, 2] = torch.tensor(rng.uniform(1.41, 1.58, n - 1))
    p[1:, 4] = (1 / ratio[1:]).clamp(0.3, 3)
    p[1:, 0] = torch.tensor(rng.uniform(0, 1, n - 1))
    return p


def case(job):
    """All draws of one arm at one radius."""
    arm, a, draws, seed, high, a_true = job
    torch.set_num_threads(1)
    t0, geom = time.time(), ARMS[arm]
    rng = np.random.default_rng(seed)
    sigma = ph.sigma_for_radius(a)
    truth = torch.tensor([[0.1, a_true, N_M + DELTA, 0.2, 1.0, 0.0, 0.0]], dtype=D)
    clean = model(truth, NU_AB, ARMS["correct"], high)
    nA = len(NU_A)
    s0 = starts(a, rng, 10)
    best, delta0 = {}, {}
    for v, nu, y in (("A", NU_A, clean[:, :nA]), ("AB", NU_AB, clean)):
        p, c = fit(y.expand(10, -1), nu, geom, sigma, s0, iters=60)
        best[v], delta0[v] = p[c.argmin()][None], float(c.min())
    y = clean + sigma * torch.tensor(rng.standard_normal((draws, len(NU_AB))))
    pA, cA = fit(y[:, :nA], NU_A, geom, sigma, best["A"].repeat(draws, 1), iters=15)
    pAB, cAB = fit(y, NU_AB, geom, sigma, best["AB"].repeat(draws, 1), iters=15)
    z = ((y[:, nA:] - model(pA, NU_B, geom)) / sigma) @ BASIS
    return {"arm": arm, "a_um": a, "high_bands": high, "a_label": a,
            "noise_free_b_A": float(best["A"][0, 1] / a - 1),
            "noise_free_b_AB": float(best["AB"][0, 1] / a - 1),
            "noise_free_delta_A": delta0["A"], "noise_free_delta_AB": delta0["AB"],
            "b_A": (pA[:, 1] / a - 1).tolist(), "b_AB": (pAB[:, 1] / a - 1).tolist(),
            "chi2_A": cA.tolist(), "chi2_AB": cAB.tolist(),
            "z_B": z.tolist(), "seconds": time.time() - t0}


def saved_case(args):
    """`case`, kept on disk so an interrupted run resumes without redoing it."""
    i, job, folder = args
    f = folder / f"{i:02d}.json"
    if not f.exists():
        f.with_suffix(".tmp").write_text(json.dumps(case(job)))
        f.with_suffix(".tmp").rename(f)
    return json.loads(f.read_text())


def summarise(rows, null):
    """``null``: independent correct-model draws, which set each 5 % critical value."""
    # A's fit predicts B only as well as noise allows, so B's residual is whitened with
    # its own covariance under the correct model at that radius.
    cov = {r["a_um"]: np.linalg.inv(np.cov(np.array(r["z_B"]).T)) for r in null}
    for r in (*rows, *null):
        z = np.array(r["z_B"])
        r["chi2_B"] = np.einsum("ij,jk,ik->i", z, cov[r["a_um"]], z).tolist()
    crit = {(r["a_um"], k): float(np.quantile(r[k], 0.95))
            for r in null for k in ("chi2_A", "chi2_B", "chi2_AB")}
    out = []
    for r in rows:
        a, rate = r["a_um"], {k: float(np.mean(np.array(r[k]) > crit[r["a_um"], k]))
                              for k in ("chi2_A", "chi2_B", "chi2_AB")}
        bA = r["noise_free_b_A"]
        shift = np.array(r["b_AB"]) - np.array(r["b_A"])
        out.append({"arm": r["arm"], "a_um": a, "high_bands": r["high_bands"], "b_A": bA,
                    "b_AB": r["noise_free_b_AB"], "delta_A": r["noise_free_delta_A"],
                    "silent_on_A": abs(bA) > 0.10 and r["noise_free_delta_A"] < DELTA_CRIT,
                    "fires": rate,
                    "median_shift_over_bias": float(np.median(np.abs(shift)) / abs(bA))
                    if abs(bA) > 0.01 else None})
    arms = [q for q in out if q["arm"] != "correct" and not q["high_bands"]]
    silent = [q for q in arms if q["silent_on_A"]]
    names = sorted({q["arm"] for q in silent})
    p1 = {n: sum(q["fires"]["chi2_B"] >= 0.80 for q in arms if q["arm"] == n) >= 2 for n in names}
    null_b = max(q["fires"]["chi2_B"] for q in out if q["arm"] == "correct" and not q["high_bands"])
    high_b = max(q["fires"]["chi2_B"] for q in out if q["high_bands"])
    p3 = float(np.median([q["median_shift_over_bias"] for q in silent])) if silent else None
    return {"cases": out, "silent_arms": names, "P1_by_arm": p1,
            "P1": bool(names) and all(p1.values()), "P2_worst_false_alarm": null_b,
            "P2": null_b <= 0.07, "P3_median_shift_over_bias": p3,
            "P3": p3 is not None and p3 >= 0.5, "P4_worst_false_alarm_high_bands": high_b,
            "P4": high_b <= 0.20}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("cmd", choices=["check", "run"])
    p.add_argument("--run-id", default="check")
    p.add_argument("--draws", type=int, default=200)
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--scratch", type=Path, required=True, help="per-case records")
    a = p.parse_args()
    if a.cmd == "run":
        text = (REPO_ROOT / "docs" / "EXPERIMENTS.md").read_text()
        if "**Status:** **APPROVED" not in text.split("\n## P3b:")[1].split("\n## ")[0]:
            raise SystemExit("P3b is not APPROVED in docs/EXPERIMENTS.md; not running")
        jobs = [(arm, r, a.draws, 31000 + 10 * i + j, False, r)
                for i, arm in enumerate(ARMS) for j, r in enumerate(RADII)]
        jobs += [("correct", r, a.draws, 32000 + j, True, r) for j, r in enumerate(RADII)]
        jobs += [("correct", r, 1000, 33000 + j, False, r) for j, r in enumerate(RADII)]
    else:
        jobs = [("correct", r, a.draws, 30000 + j, False, r) for j, r in enumerate(RADII)]
        jobs += [("correct", r, 4, 30100 + j, False, 1.07 * r) for j, r in enumerate(RADII)]
    with Run("p3b", a.run_id, config={k: str(v) for k, v in vars(a).items()}, seeds={"first": jobs[0][3]}) as run:
        with mp.get_context("spawn").Pool(a.workers) as pool:
            a.scratch.mkdir(parents=True, exist_ok=True)
            rows = pool.map(saved_case, [(i, j, a.scratch) for i, j in enumerate(jobs)],
                            chunksize=1)
        if a.cmd == "run":
            rep = summarise(rows[:-3], rows[-3:])
        else:
            rep = {"cases": [{k: v for k, v in r.items() if not isinstance(v, list)}
                             | {"median_chi2": {k: float(np.median(r[k])) for k in
                                                ("chi2_A", "chi2_AB")},
                                "sd_b_A": float(np.std(r["b_A"])),
                                "sd_b_AB": float(np.std(r["b_AB"]))} for r in rows],
                   "expected_chi2": {"chi2_A": len(NU_A) - 7, "chi2_AB": len(NU_AB) - 7}}
        (run.dir / "report.json").write_text(json.dumps(rep, indent=1) + "\n")
        print(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main()
