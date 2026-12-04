"""E1e Part C: does the radius survive model error in paraffin?

docs/EXPERIMENTS.md -> E1e -> "Part C" (APPROVED, Chris 2026-12-04).
Request: comms/2026-12-04_mac_to_watford_10.md.

Part B showed that in paraffin, with the ideal model, one spectrum pins the
radius to about +/-10-15 %. In air, E1d found two real model errors bias it
badly: size spread (+34-36 %) and the collection aperture (-15 to -59 %). Do
they still, where the distortion is about 11x milder?

**Task 0 gates everything**: Part B's free-a refit never moved, so nothing
here runs until the fixed refit is shown to recover a known offset. The
diagnosis is in `descatter/refit.py`.

E1d's generators are reused through the medium reduction: in-medium Mie is
vacuum Mie at (n_m*nu, n/n_m, k/n_m), so they are called with those arguments,
and the aperture uses NA/n_m for refraction at a flat paraffin-air surface.
`misspec.py`, `medium.py`, `physics.py` and every earlier script are untouched.

Run:  .venv/bin/python -m scripts.e1e_part_c {task0,controls,main,figure}
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
import time

import numpy as np

from descatter.provenance import REPO_ROOT, Run
from scripts.e1e_part_b import (CHI2_90, DELTA_CRIT, F_BETA_TRUE, LAMBDAS, N_M,
                                N_STARTS, PARAMS, PHI_TRUE, _on_bound, _window,
                                classify_arm_m, local_minima, snr10)

OUT = REPO_ROOT / "results" / "e1e_part_c"
PART_B = REPO_ROOT / "results" / "e1e_part_b"

DELTAS = [-0.04, 0.06, 0.10]
PRIMARY_DELTA = 0.06
RADII = [3.0, 3.5, 4.0]
S_SPREAD = 0.10          # E1d's primary size spread
NA = 0.62                # E1d's primary aperture; the Cary 620's 15x objective
SEED_BASE = 996000
N_WORKERS = 18
BUDGET_H = 3.0

#: task 0 thresholds, from the plan
T_B_TOL = 0.1            # percentage points
T12_CHI2 = 0.001
T3_CHI2 = 1e-6


# --------------------------------------------------------------------------
# generators, through the medium reduction
# --------------------------------------------------------------------------
def qext_polydisperse_medium(nu, a_um, n, k, s, n_m=N_M, n_nodes=21):
    """E1d's size-spread generator for a sphere in a medium."""
    from descatter import misspec as ms

    nu = np.asarray(nu, dtype=float)
    return ms.qext_polydisperse(n_m * nu, a_um, np.asarray(n) / n_m,
                                np.asarray(k) / n_m, s, n_nodes=n_nodes)


def qext_na_medium(nu, a_um, n, k, na, n_m=N_M):
    """E1d's aperture generator in a medium.

    The cone's half-angle inside the wax is asin(NA/n_m), refraction at a flat
    paraffin-air surface, so the in-medium NA is NA/n_m. Fresnel losses are
    ignored, as the plan states.
    """
    from descatter import misspec as ms

    nu = np.asarray(nu, dtype=float)
    return ms.qext_na(n_m * nu, a_um, np.asarray(n) / n_m,
                      np.asarray(k) / n_m, na / n_m)


def _truth_nk(nu, delta: float, n_m: float = N_M):
    from descatter import physics as ph

    def kf(w):
        return ph.tissue_k(w, F_BETA_TRUE, 1.0)

    k = kf(nu)
    n = (n_m + delta) + ph.kk_dn_extended(nu, kf)
    return n.numpy(), k.numpy()


def generate(nu, a_true, arm, delta, level=None, n_m=N_M):
    """Data for one case. The ONLY place a generator is called."""
    import torch

    from descatter import medium as md
    from descatter import physics as ph

    n, k = _truth_nk(nu, delta, n_m)
    nun = nu.numpy()
    if arm == "P":
        q = qext_polydisperse_medium(nun, a_true, n, k,
                                     S_SPREAD if level is None else level, n_m)
    elif arm == "N":
        q = qext_na_medium(nun, a_true, n, k, NA if level is None else level, n_m)
    elif arm == "null":
        q = md.qext_mie_medium(nun, a_true, n, k, n_m)
    else:
        raise ValueError(arm)
    a_app, _ = ph.apparent_absorbance(torch.as_tensor(q, dtype=ph.DTYPE), PHI_TRUE)
    return a_app.numpy()


# --------------------------------------------------------------------------
# one case: Part B's profile, then the FIXED refit from every local minimum
# --------------------------------------------------------------------------
def _solve_case(job: dict) -> dict:
    import torch
    from scipy.optimize import minimize

    torch.set_num_threads(1)
    from descatter import infer_e1 as inf
    from descatter import medium as md
    from descatter import physics as ph
    from descatter import refit as rf

    t0 = time.perf_counter()
    a_true, delta = job["a_um"], job["delta"]
    nu = ph.wavenumber_grid()
    sel = _window(nu).numpy()
    sigma = ph.sigma_for_radius(a_true)
    data = job.get("data")
    if data is None:
        data = generate(nu, a_true, job["arm"], delta, job.get("level"))
    else:
        data = np.asarray(data, dtype=float)

    def problem(fixed):
        return inf.E1Problem(nu=nu, data=data, sigma=sigma, condition="raw",
                             fixed=fixed, gauge=False)

    def model(p, vec):
        th = ph.Theta(**p.full_theta(vec))
        with torch.no_grad():
            out = md.forward_medium(nu, th, n_m=N_M, exact_mie=True)
        return out

    def chi2_of(p, vec):
        out = model(p, vec)
        if not bool(out["valid"].all()):
            return 1e18
        r = (p.target - out["A_app"].numpy())[sel]
        return float(r @ r / sigma**2)

    rng = np.random.default_rng(job["seed"])
    deadline = job.get("deadline")
    solved, warm, timed_out = {}, {}, False

    # the profile keeps Part B's optimiser, so the profiles stay comparable
    for lam in sorted(LAMBDAS, key=lambda L: abs(L - 1.0)):
        if deadline and time.perf_counter() > deadline:
            timed_out = True
            break
        p = problem({"a_um": lam * a_true})
        names = p.free_names
        bounds = [p.bounds[n] for n in names]
        lo = np.array([b[0] for b in bounds])
        hi = np.array([b[1] for b in bounds])
        base = {"f_beta": F_BETA_TRUE, "phi": PHI_TRUE,
                "baseline_offset": 0.0, "baseline_slope": 0.0}
        ridge = {**base, "n_inf": N_M + delta / lam, "amplitude": 1.0 / lam}
        mirror = {**base, "n_inf": N_M - delta / lam, "amplitude": 1.0 / lam}
        truth_pt = {**base, "n_inf": N_M + delta, "amplitude": 1.0}
        starts = [list(np.clip([d[n] for n in names], lo, hi))
                  for d in (ridge, mirror, truth_pt)]
        if warm:
            starts.append(list(warm[min(warm, key=lambda L: abs(L - lam))]))
        while len(starts) < N_STARTS:
            starts.append(list(np.clip(np.array(starts[0])
                                       + rng.normal(0, 0.15, lo.size) * (hi - lo),
                                       lo, hi)))
        best, bx, bres = np.inf, None, None
        for s0 in starts:
            r = minimize(lambda v: chi2_of(p, v), np.clip(s0, lo, hi),
                         method="L-BFGS-B", bounds=bounds,
                         options={"maxiter": 2000, "maxfun": 20000, "eps": 1e-7})
            if r.fun < best:
                best, bx, bres = float(r.fun), list(r.x), r
        warm[lam] = bx
        full = p.full_theta(bx)
        vals = {k: float(full[k]) for k in PARAMS}
        solved[lam] = {"chi2": best, "params": vals,
                       "on_bound": _on_bound(vals, p.bounds),
                       "exit_status": int(bres.status), "message": str(bres.message),
                       "nfev": int(bres.nfev), "x": bx}

    lams = sorted(solved)
    curve = [solved[L]["chi2"] for L in lams]

    refits = []
    if curve:
        pf = problem({})
        fnames = pf.free_names
        fb = [pf.bounds[n] for n in fnames]

        def residual(vec):
            out = model(pf, vec)
            if not bool(out["valid"].all()):
                return np.full(int(sel.sum()), 1e6)
            return ((pf.target - out["A_app"].numpy())[sel]) / sigma

        for i in local_minima(curve):
            if deadline and time.perf_counter() > deadline:
                timed_out = True
                break
            L = lams[i]
            d = dict(solved[L]["params"])
            d["a_um"] = L * a_true
            r = rf.refit_free_a(residual, [d[n] for n in fnames], fb)
            full = pf.full_theta(list(r.x))
            vals = {k: float(full[k]) for k in PARAMS}
            resid = residual(r.x)
            refits.append({
                "from_lambda": L, "chi2": r.chi2, "params": vals,
                "on_bound": _on_bound(vals, pf.bounds),
                "a_fit_um": vals["a_um"], "bias": vals["a_um"] / a_true - 1.0,
                "exit_status": r["status"], "message": r["message"],
                "nfev": r["nfev"], "optimality": r["optimality"],
                "max_abs_residual_sigma": float(np.max(np.abs(resid))),
            })

    out = {k: job[k] for k in ("kind", "label", "seed", "arm", "a_um", "delta")}
    out["lambdas"] = lams
    out["chi2"] = curve
    out["solved"] = {str(L): {k: v for k, v in solved[L].items() if k != "x"}
                     for L in lams}
    out["refits"] = refits
    out["timed_out"] = timed_out
    out["wall_s"] = round(time.perf_counter() - t0, 1)
    return _summarise(out, a_true)


def _summarise(out: dict, a_true: float) -> dict:
    curve, lams, refits = out["chi2"], out["lambdas"], out["refits"]
    if not curve or not refits:
        out["verdict"] = "CAPPED" if out["timed_out"] else "INCOMPLETE"
        return out
    best = min(refits, key=lambda r: r["chi2"])
    floor = min(min(curve), best["chi2"])
    dchi2 = [c - floor for c in curve]
    inside = [L for L, d in zip(lams, dchi2) if d <= CHI2_90]
    out.update({
        "dchi2": dchi2, "misfit_delta": floor,
        "delta_ge_crit": bool(floor >= DELTA_CRIT),
        "interval_lambda": [min(inside), max(inside)] if inside else None,
        "interval_contains_1": bool(inside and min(inside) <= 1.0 <= max(inside)),
        "SNR10": snr10(lams, dchi2),
        "n_local_minima": len(refits),
        "best_refit": best,
        "bias": best["bias"],
        "n_inf_fit": best["params"]["n_inf"],
        "f_beta_error": best["params"]["f_beta"] - F_BETA_TRUE,
        "active_bounds": best["on_bound"],
        "max_abs_residual_sigma": best["max_abs_residual_sigma"],
        "class": classify_arm_m(best["bias"], floor),
    })
    return out


# --------------------------------------------------------------------------
def _jobs_main() -> list[dict]:
    jobs, i = [], 0
    for arm in ("P", "N"):
        for d in DELTAS:
            for a in RADII:
                jobs.append({"kind": "case", "arm": arm, "delta": d, "a_um": a,
                             "label": f"{arm}D{d:+.2f}a{a}", "seed": SEED_BASE + i})
                i += 1
    return jobs


def _run(jobs, run_id, cap_h, extra=None):
    OUT.mkdir(parents=True, exist_ok=True)
    stream = OUT / f"{run_id}_cases.jsonl"
    t0 = time.perf_counter()
    jobs = [{**j, "deadline": t0 + cap_h * 3600} for j in jobs]
    res = []
    with Run("e1e_part_c", run_id, config={
            "lambdas": LAMBDAS, "n_starts": N_STARTS, "n_m": N_M,
            "deltas": DELTAS, "radii": RADII, "s_spread": S_SPREAD, "na": NA,
            "delta_crit": DELTA_CRIT, "seed_base": SEED_BASE, "cap_h": cap_h,
            "workers": N_WORKERS,
            "refit": "descatter.refit.refit_free_a (least_squares, trf, scaled)",
            "profile_optimiser": "Part B's L-BFGS-B, unchanged",
            "jobs": [{k: v for k, v in j.items() if k not in ("deadline", "data")}
                     for j in jobs],
            **(extra or {})}) as run:
        ctx = mp.get_context("spawn")
        with ctx.Pool(min(N_WORKERS, len(jobs))) as pool:
            for r in pool.imap_unordered(_solve_case, jobs):
                res.append(r)
                with open(stream, "a") as fh:
                    fh.write(json.dumps(r) + "\n")
                print(f"  {len(res)}/{len(jobs)}  {r['label']:>14}  "
                      f"{r.get('class','?'):>8}  b={100*r.get('bias', float('nan')):+7.2f}%  "
                      f"d={r.get('misfit_delta', float('nan')):9.3e}  "
                      f"{r['wall_s']:6.1f}s{'  CAPPED' if r['timed_out'] else ''}",
                      flush=True)
        wall = time.perf_counter() - t0
        run.notes["wall_h"] = round(wall / 3600, 4)
        run.notes["cases"] = len(res)
    return res, wall


def main() -> None:
    for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[v] = "1"
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["task0", "controls", "main", "figure"])
    args = ap.parse_args()
    if args.mode == "task0":
        from scripts._e1e_c_task0 import run_task0
        run_task0()
    elif args.mode == "controls":
        from scripts._e1e_c_stages import run_controls
        run_controls()
    elif args.mode == "main":
        from scripts._e1e_c_stages import run_main
        run_main()
    else:
        from scripts._e1e_c_stages import figure
        figure()


if __name__ == "__main__":
    main()
