"""E1c: does exact Mie break ADA's size-index ridge? (request 04 tasks 1-4)

See docs/EXPERIMENTS.md, E1c (APPROVED 2026-12-01). The design, thresholds and
criteria are the mac's, written before any run; this implements them.

In ADA the spectrum sees a only through a(n_inf - 1) and a*amplitude, so one
spectrum gives no radius unless n_inf is known. That is prior art (Konevskikh
et al. 2016, Faraday Discuss. 187:235-57, doi:10.1039/c5fd00171d). Exact Mie
depends on size and index separately. At tissue SNR, is that enough?

For each radius and condition, a is FIXED at lam * a_true on 25 lam values in
[2/3, 4/3] and every other free parameter is minimised. Three modes:

  main       exact Mie, n_inf free          -- the question
  negative   ADA, n_inf free                -- must NOT fire: the ridge is
                                               exact, so dchi2 < 0.01 everywhere
  positive   ADA, n_inf fixed at 1.40       -- must fire: dchi2 > 2.706 at
                                               lam 0.95 and 1.05, raw

Data are noise-free, so chi2 is the expected dchi2.

Run:  OMP_NUM_THREADS=1 .venv/bin/python -m scripts.e1c_ridge_profile MODE
      MODE in {smoke, controls, main}
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
import time

import numpy as np

from descatter.provenance import REPO_ROOT, Run

OUT = REPO_ROOT / "results" / "e1c"
RADII = [0.25, 1.0, 2.0, 3.0, 3.5, 4.0, 5.0, 6.0]
CONDITIONS = ("raw", "preprocessed")
H1_RADII = [3.0, 3.5, 4.0]
F_BETA_TRUE = 0.1          # inside its prior, to avoid E1's boundary effect
N_INF_TRUE = 1.40
PHI_TRUE = 0.20
TISSUE_SNR = 295.0
CHI2_90 = 2.706
N_STARTS = 8
N_WORKERS = 14
#: the 5 values E1c requires exactly, plus 20 spanning the range = 25
LAMBDAS = sorted(set(np.round(np.linspace(2 / 3, 4 / 3, 20), 10))
                 | {0.9, 0.95, 1.0, 1.05, 1.1})

MODES = {
    "main": {"exact_mie": True, "fix_n_inf": False},
    "negative": {"exact_mie": False, "fix_n_inf": False},
    "positive": {"exact_mie": False, "fix_n_inf": True},
}


def _profile_one(job: dict) -> dict:
    """One (radius, condition, mode): the whole lam profile."""
    import torch
    from scipy.optimize import minimize

    torch.set_num_threads(1)
    from descatter import infer_e1 as inf
    from descatter import physics as ph

    a_true, cond, mode = job["a_um"], job["condition"], job["mode"]
    spec = MODES[mode]
    nu = ph.wavenumber_grid()
    sigma = ph.sigma_for_radius(a_true)

    truth = ph.Theta(f_beta=F_BETA_TRUE, a_um=a_true, n_inf=N_INF_TRUE,
                     phi=PHI_TRUE, amplitude=1.0)
    with torch.no_grad():
        data = ph.forward(nu, truth, exact_mie=spec["exact_mie"])["A_app"].numpy()

    def make_problem(lam: float):
        fixed = {"a_um": lam * a_true}
        if spec["fix_n_inf"]:
            fixed["n_inf"] = N_INF_TRUE
        p = inf.E1Problem(nu=nu, data=data, sigma=sigma, condition=cond,
                          fixed=fixed, gauge=False)
        p.exact_mie = spec["exact_mie"]
        return p

    def chi2_of(p, vec):
        th = ph.Theta(**p.full_theta(vec))
        with torch.no_grad():
            out = ph.forward(nu, th, exact_mie=spec["exact_mie"])
        if not bool(out["valid"].all()):
            return 1e18
        y = out["A_app"].numpy()
        if p._pre is not None:
            y = p._pre(y)
            r, _, _ = inf.profile_scale_offset(p.target, y)
        else:
            r = p.target - y
        return float(r @ r / p.sigma_eff**2)

    rng = np.random.default_rng(job["seed"])
    results, warm = {}, {}
    # sweep outward from lam = 1 so each lam can start from its neighbour
    order = sorted(LAMBDAS, key=lambda L: abs(L - 1.0))
    for lam in order:
        p = make_problem(lam)
        names = p.free_names
        bounds = [p.bounds[n] for n in names]

        def vec_from(d):
            return [d[n] for n in names]

        # start 1: the ADA ridge point for this lam
        ridge = {"f_beta": F_BETA_TRUE, "n_inf": 1.0 + 0.4 / lam, "phi": PHI_TRUE,
                 "amplitude": 1.0 / lam, "baseline_offset": 0.0,
                 "baseline_slope": 0.0, "a_um": lam * a_true}
        truth_pt = {**ridge, "n_inf": N_INF_TRUE, "amplitude": 1.0}
        starts = [vec_from(ridge), vec_from(truth_pt)]
        # start 3: the nearest already-solved lam's solution
        if warm:
            nearest = min(warm, key=lambda L: abs(L - lam))
            starts.append(list(warm[nearest]))
        # fill to N_STARTS with perturbations of the ridge point
        while len(starts) < N_STARTS:
            q = np.array(vec_from(ridge), dtype=float)
            lo = np.array([b[0] for b in bounds]); hi = np.array([b[1] for b in bounds])
            q = np.clip(q + rng.normal(0, 0.15, q.size) * (hi - lo), lo, hi)
            starts.append(list(q))

        best, best_x = np.inf, None
        for s0 in starts:
            s0 = np.clip(s0, [b[0] for b in bounds], [b[1] for b in bounds])
            r = minimize(lambda v: chi2_of(p, v), s0, method="L-BFGS-B",
                         bounds=bounds, options={"maxiter": 2000, "maxfun": 20000,
                                                 "eps": 1e-7})
            if r.fun < best:
                best, best_x = float(r.fun), list(r.x)
        warm[lam] = best_x
        d = dict(zip(names, best_x))
        results[lam] = {"chi2": best, "n_inf": d.get("n_inf", N_INF_TRUE),
                        "amplitude": d["amplitude"], "f_beta": d["f_beta"],
                        "phi": d["phi"]}

    ref = results[1.0]["chi2"]
    lams = sorted(results)
    dchi2 = {L: results[L]["chi2"] - ref for L in lams}

    # 90 % profile interval {lam : dchi2 <= 2.706}, with edge flags
    inside = [L for L in lams if dchi2[L] <= CHI2_90]
    lo_edge = bool(inside and inside[0] == lams[0])
    hi_edge = bool(inside and inside[-1] == lams[-1])
    interval = [min(inside), max(inside)] if inside else [np.nan, np.nan]

    d09 = dchi2[min(lams, key=lambda L: abs(L - 0.9))]
    d11 = dchi2[min(lams, key=lambda L: abs(L - 1.1))]
    worst = min(d09, d11)
    snr10 = float(TISSUE_SNR * np.sqrt(CHI2_90 / worst)) if worst > 0 else float("inf")

    return {
        "a_um": a_true, "condition": cond, "mode": mode, "sigma_AU": sigma,
        "lambdas": lams,
        "dchi2": [dchi2[L] for L in lams],
        "chi2_at_lam1": ref,
        "n_inf_fit": [results[L]["n_inf"] for L in lams],
        "amplitude_fit": [results[L]["amplitude"] for L in lams],
        "interval_lambda": interval,
        "interval_hits_low_edge": lo_edge, "interval_hits_high_edge": hi_edge,
        "interval_within_10pc": bool(inside and interval[0] >= 0.9 - 1e-9
                                     and interval[1] <= 1.1 + 1e-9),
        "dchi2_at_0.9": d09, "dchi2_at_1.1": d11,
        "SNR10": snr10,
        "max_dchi2": float(max(dchi2.values())),
    }


#: re-project once this fraction of profiles is done and stop if over budget.
#: One start's call count at lam = 1 may not hold far from it (mac, 2026-12-01).
RECHECK_FRACTION = 0.25
BUDGET_H = 2.0


def _run(jobs, run_id, extra=None, budget_check=False):
    print(f"{len(jobs)} profiles on {min(N_WORKERS, len(jobs))} workers", flush=True)
    t0 = time.perf_counter()
    with Run("e1c", run_id,
             config={"lambdas": LAMBDAS, "n_starts": N_STARTS, "radii": RADII,
                     "f_beta_true": F_BETA_TRUE, "n_inf_true": N_INF_TRUE,
                     "tissue_snr": TISSUE_SNR, "jobs": jobs, **(extra or {})},
             seeds={"base": 900000}) as run:
        ctx = mp.get_context("spawn")
        with ctx.Pool(min(N_WORKERS, len(jobs))) as pool:
            res = []
            checkpoint = max(1, int(round(RECHECK_FRACTION * len(jobs))))
            for i, r in enumerate(pool.imap_unordered(_profile_one, jobs), 1):
                res.append(r)
                print(f"  {i}/{len(jobs)}  {(time.perf_counter()-t0)/60:.1f} min", flush=True)
                if budget_check and i == checkpoint:
                    el = time.perf_counter() - t0
                    proj = el / i * len(jobs) / 3600
                    print(f"  RE-PROJECTION at {i}/{len(jobs)}: {proj:.2f} h "
                          f"against a {BUDGET_H} h budget", flush=True)
                    # record it, so the check leaves evidence even if stdout is
                    # piped through tail -- which is how I lost it the first time
                    run.notes["reprojection"] = {
                        "at_profile": i, "of": len(jobs),
                        "elapsed_h": el / 3600, "projected_h": proj,
                        "budget_h": BUDGET_H, "over_budget": bool(proj > BUDGET_H)}
                    if proj > BUDGET_H:
                        pool.terminate()
                        raise SystemExit(
                            f"re-projection {proj:.2f} h exceeds the {BUDGET_H} h "
                            "budget; stopping and reporting, as the request requires")
        run.notes["wall_s"] = round(time.perf_counter() - t0, 1)
    return res, time.perf_counter() - t0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["smoke", "controls", "main"])
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)

    if args.mode == "smoke":
        import torch

        from descatter import physics as ph
        nu = ph.wavenumber_grid()
        th = ph.Theta(f_beta=F_BETA_TRUE, a_um=3.5)
        for tag, em in (("ADA", False), ("exact Mie", True)):
            t0 = time.perf_counter()
            for _ in range(20):
                with torch.no_grad():
                    ph.forward(nu, th, exact_mie=em)
            print(f"  {tag:10s} {(time.perf_counter()-t0)/20*1000:7.2f} ms / forward()",
                  flush=True)

        jobs = [{"a_um": 3.5, "condition": "raw", "mode": "main", "seed": 900000}]
        res, wall = _run(jobs, "smoke")
        r = res[0]
        print(f"\nsmoke: a=3.5 raw main — {wall:.0f} s for one profile "
              f"({len(LAMBDAS)} lambdas x {N_STARTS} starts)")
        print(f"  interval lambda {r['interval_lambda']}, within +/-10 %: "
              f"{r['interval_within_10pc']}, SNR10 {r['SNR10']:.1f}")
        n_main = len(RADII) * len(CONDITIONS)
        n_ctrl = len(RADII) * len(CONDITIONS) * 2
        print(f"\nPROJECTION at {wall:.0f} s per profile on {N_WORKERS} workers:")
        for tag, n in (("controls (2 modes)", n_ctrl), ("main", n_main),
                       ("all", n_ctrl + n_main)):
            h = n * wall / 3600 / N_WORKERS
            print(f"  {tag:20s} {n:3d} profiles -> {h:5.2f} h")
        (OUT / "smoke_projection.json").write_text(json.dumps({
            "seconds_per_profile": wall, "n_workers": N_WORKERS,
            "n_profiles": {"controls": n_ctrl, "main": n_main},
            "projected_hours": {"controls": n_ctrl * wall / 3600 / N_WORKERS,
                                "main": n_main * wall / 3600 / N_WORKERS,
                                "all": (n_ctrl + n_main) * wall / 3600 / N_WORKERS},
            "budget_hours": 2.0, "smoke_result": r}, indent=2) + "\n")
        return

    if args.mode == "controls":
        jobs = [{"a_um": a, "condition": c, "mode": m, "seed": 900000 + i}
                for i, (a, c, m) in enumerate(
                    (a, c, m) for m in ("negative", "positive")
                    for a in RADII for c in CONDITIONS)]
        res, wall = _run(jobs, "controls")
        neg = [r for r in res if r["mode"] == "negative"]
        pos = [r for r in res if r["mode"] == "positive"]
        neg_ok = all(r["max_dchi2"] < 0.01 for r in neg)
        # E1c registers lambda 0.95 and 1.05 for this gate, NOT 0.9/1.1. Those
        # sit nearer lambda = 1 where dchi2 is smaller, so testing 0.9/1.1 was
        # more permissive than registered (mac, d803ac4). SNR10 keeps 0.9/1.1,
        # which is how E1c defines it.
        def _at(r, t):
            lam = np.array(r["lambdas"])
            return float(np.array(r["dchi2"])[int(np.argmin(abs(lam - t)))])

        pos_ok = all(_at(r, 0.95) > CHI2_90 and _at(r, 1.05) > CHI2_90
                     for r in pos if r["condition"] == "raw")
        rep = {"criteria": {"negative": "max dchi2 < 0.01 at every lam, radius, condition",
                            "positive": "raw dchi2 > 2.706 at lam 0.95 and 1.05, every radius"},
               "NEGATIVE_PASS": bool(neg_ok), "POSITIVE_PASS": bool(pos_ok),
               "BOTH_PASS": bool(neg_ok and pos_ok),
               "wall_s": round(wall, 1), "profiles": res}
        (OUT / "controls").mkdir(exist_ok=True)
        (OUT / "controls" / "controls.json").write_text(json.dumps(rep, indent=2) + "\n")
        print(f"\nNEGATIVE (max dchi2 < 0.01): {'PASS' if neg_ok else 'FAIL'}  "
              f"worst {max(r['max_dchi2'] for r in neg):.3e}")
        print(f"POSITIVE (raw dchi2 > 2.706 at 0.9/1.1): {'PASS' if pos_ok else 'FAIL'}  "
              f"worst {min(min(_at(r,0.95), _at(r,1.05)) for r in pos if r['condition']=='raw'):.3f}")
        print(f"BOTH PASS: {neg_ok and pos_ok}")
        return

    # main
    ctrl = json.loads((OUT / "controls" / "controls.json").read_text())
    if not ctrl["BOTH_PASS"]:
        raise SystemExit("controls did not pass; the main profile must not run")
    jobs = [{"a_um": a, "condition": c, "mode": "main", "seed": 910000 + i}
            for i, (a, c) in enumerate((a, c) for a in RADII for c in CONDITIONS)]
    res, wall = _run(jobs, "main", budget_check=True)
    raw_h1 = [r for r in res if r["condition"] == "raw" and r["a_um"] in H1_RADII]
    broken = all(r["interval_within_10pc"] for r in raw_h1)
    holds = all(r["max_dchi2"] < CHI2_90 for r in raw_h1)
    verdict = "broken" if broken else ("holds" if holds else "partial")
    (OUT / "profile.json").write_text(json.dumps(
        {"wall_s": round(wall, 1), "profiles": res}, indent=2) + "\n")
    (OUT / "verdict.json").write_text(json.dumps({
        "criteria": {
            "broken": "raw 90 % interval within lam [0.9, 1.1] at a = 3, 3.5, 4 um",
            "holds": "raw dchi2 < 2.706 across the whole lam range at those radii"},
        "judged_on": {"condition": "raw", "radii_um": H1_RADII},
        "VERDICT": verdict,
        "per_radius": [{k: r[k] for k in
                        ("a_um", "condition", "interval_lambda", "interval_within_10pc",
                         "interval_hits_low_edge", "interval_hits_high_edge",
                         "SNR10", "max_dchi2")} for r in res],
    }, indent=2) + "\n")
    print(f"\nE1c VERDICT: {verdict.upper()}")
    for r in sorted(res, key=lambda r: (r["condition"], r["a_um"])):
        print(f"  {r['condition']:>13} a={r['a_um']:4.2f}  interval lam "
              f"[{r['interval_lambda'][0]:.3f}, {r['interval_lambda'][1]:.3f}]  "
              f"within10% {str(r['interval_within_10pc']):>5}  SNR10 {r['SNR10']:9.1f}")


if __name__ == "__main__":
    for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(v, "1")
    main()
