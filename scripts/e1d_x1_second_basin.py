"""E1d extra analysis x1: refit four cases from their second basin.

docs/EXPERIMENTS.md -> "E1d extra analysis x1" (APPROVED, Chris 2026-12-02,
"Yes, refit them"). Request: comms/2026-12-02_mac_to_watford_06.md.

**A labelled extra, chosen after seeing E1d's results.** It does not change
E1d's registered verdicts, `cases.json` or `verdict.json`, and writes nothing
under `results/e1d/`.

Why: E1d's refit started a second basin only when its profile Delta chi^2 was
below 10, a threshold set for chi^2 on the scale of hundreds. On this data
chi^2 runs to 1e4-5e5, so four cases have a second minimum 6e3-1.1e4 away that
was never explored. If the true optimum is there, those four radii are wrong.

The fit set-up below is copied from `scripts/e1d_misspec.py::_fit_case` and
must stay identical to it: same data, bounds (`gauge=False`), sigma,
`sigma_eff`, starts and optimiser settings. `_fit_case` itself is untouched.

Run:  .venv/bin/python -m scripts.e1d_x1_second_basin {smoke,run}
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
import time
from pathlib import Path

import numpy as np

from descatter.provenance import REPO_ROOT, Run

OUT = REPO_ROOT / "results" / "e1d_x1"
E1D = REPO_ROOT / "results" / "e1d"

#: the four cases, by their registered E1d seed (EXPERIMENTS.md, x1)
CASE_SEEDS = [990000, 990008, 990005, 990014]
#: seeds for this analysis: 991000 + the case's E1d index
SEED_BASE = 991000
#: a second basin must be this far in lambda from the best grid point
BASIN_GAP = 0.05
#: chi^2 difference that counts as a real difference, not a tie
TIE = 2.706
#: a re-solved grid chi^2 may exceed its stored value by this factor and no more
REPRO_SLACK = 1.001
#: the reproduction control's tolerances
REPRO_DELTA_FRAC = 0.001        # delta no worse than E1d's by > 0.1 %
REPRO_B_POINTS = 0.1            # same b to 0.1 percentage points
BUDGET_H = 0.5
N_WORKERS = 5

# E1d's truth, copied
F_BETA_TRUE, N_INF_TRUE, PHI_TRUE = 0.1, 1.40, 0.20
N_STARTS = 8
PARAMS = ("f_beta", "a_um", "n_inf", "phi", "amplitude",
          "baseline_offset", "baseline_slope")


# --------------------------------------------------------------------------
# the outcome rule, pure so it can be unit-tested without running a fit
# --------------------------------------------------------------------------
def classify(chi2_second: float, delta: float, resolved_second: float,
             stored_second: float, reproduction_ok: bool) -> str:
    """The outcome rule exactly as EXPERIMENTS.md -> x1 defines it.

    - SWITCH: chi2_2 < delta - 2.706.
    - TIE: within +/- 2.706.
    - STAY: chi2_2 > delta + 2.706 AND the second lambda's re-solved chi^2 is
      <= 1.001 x its stored value. If that check fails the basin was not
      reached, so INCONCLUSIVE.
    - A failed reproduction control makes the case INCONCLUSIVE, except for a
      SWITCH, which is a better fit whatever the control says.
    """
    if chi2_second < delta - TIE:
        return "SWITCH"
    if not reproduction_ok:
        return "INCONCLUSIVE"
    if chi2_second <= delta + TIE:
        return "TIE"
    if resolved_second <= REPRO_SLACK * stored_second:
        return "STAY"
    return "INCONCLUSIVE"


def on_bounds(fit: dict, bounds: dict) -> dict:
    """Which of the seven fitted parameters sit on a bound, and which end."""
    out = {}
    for name, value in fit.items():
        lo, hi = bounds[name]
        tol = max(1e-9, 1e-6 * (hi - lo))
        if abs(value - lo) <= tol:
            out[name] = "lo"
        elif abs(value - hi) <= tol:
            out[name] = "hi"
    return out


# --------------------------------------------------------------------------
# the cases, read from cases.json rather than retyped (request 06, task 1)
# --------------------------------------------------------------------------
def _basin_lambdas(case: dict) -> dict:
    """The best grid lambda, the second basin's lambda, and its neighbours."""
    lams = list(np.asarray(case["lambdas"], dtype=float))
    d = np.asarray(case["dchi2"], dtype=float)
    order = np.argsort(d)
    best = lams[int(order[0])]
    second = None
    for i in order[1:]:
        if abs(lams[int(i)] - best) > BASIN_GAP:
            second = lams[int(i)]
            break
    if second is None:
        raise ValueError(f"no second basin for seed {case['seed']}")
    i2 = lams.index(second)
    neighbours = [lams[j] for j in (i2 - 1, i2 + 1) if 0 <= j < len(lams)]
    return {"best": best, "second": second, "neighbours": neighbours,
            "stored_chi2_at_second": float(case["delta"] + d[i2]),
            "stored_delta": float(case["delta"]), "stored_bias": float(case["bias"])}


def load_jobs() -> list[dict]:
    cases = json.loads((E1D / "cases.json").read_text())["cases"]
    by_seed = {c["seed"]: c for c in cases}
    jobs = []
    for seed in CASE_SEEDS:
        c = by_seed[seed]
        b = _basin_lambdas(c)
        jobs.append({
            "kind": "case", "label": f"{c['arm']}{c['level']}a{c['a_um']}",
            "e1d_seed": seed, "seed": SEED_BASE + CASE_SEEDS.index(seed),
            "arm": c["arm"], "level": c["level"], "a_um": c["a_um"],
            "stored_fit": {k: c[f"{k}_fit"] if f"{k}_fit" in c else None
                           for k in ("n_inf", "f_beta", "phi", "amplitude")},
            "stored_a_fit_um": c["a_fit_um"],
            **b,
        })
    return jobs


def control_jobs() -> list[dict]:
    """Positive and negative checks on E1d's exact-model null data at 3 um.

    Both use the same data. The positive names 4/3 as the recorded best and 1.0
    as the second basin, so a correct code must SWITCH to the truth. The
    negative swaps them, and must not SWITCH; a refit that slides back to the
    truth gives TIE, which the plan allows.
    """
    ctrl = json.loads((E1D / "controls" / "controls.json").read_text())["cases"]
    null3 = next(c for c in ctrl if c["arm"] == "null_mie" and c["a_um"] == 3.0)
    lams = list(np.asarray(null3["lambdas"], dtype=float))
    d = np.asarray(null3["dchi2"], dtype=float)
    stored = {float(L): float(null3["delta"] + dd) for L, dd in zip(lams, d)}
    hi, lo = max(lams), 1.0
    common = {"kind": "control", "arm": "null_mie", "level": {}, "a_um": 3.0,
              "stored_delta": None, "stored_bias": 0.0, "stored_fit": {},
              "stored_a_fit_um": 3.0}
    return [
        {**common, "label": "positive", "seed": SEED_BASE + 90,
         "best": hi, "second": lo,
         "neighbours": [L for L in (lams[lams.index(lo) - 1],
                                    lams[lams.index(lo) + 1]) if L != lo],
         "stored_chi2_at_second": stored[lo]},
        {**common, "label": "negative", "seed": SEED_BASE + 91,
         "best": lo, "second": hi,
         "neighbours": [lams[lams.index(hi) - 1]],
         "stored_chi2_at_second": stored[hi]},
    ]


# --------------------------------------------------------------------------
# the fit, copied from e1d_misspec._fit_case
# --------------------------------------------------------------------------
def _solve_case(job: dict) -> dict:
    import torch
    from scipy.optimize import minimize

    torch.set_num_threads(1)
    from descatter import infer_e1 as inf
    from descatter import misspec as ms
    from descatter import physics as ph
    from scripts.e1d_misspec import _generate

    t0 = time.perf_counter()
    a_true = job["a_um"]
    nu = ph.wavenumber_grid()
    sigma = ph.sigma_for_radius(a_true)
    data = _generate(nu, a_true, job["arm"], job["level"])
    guard_before = dict(ms.GENERATOR_CALLS)

    def problem(fixed):
        return inf.E1Problem(nu=nu, data=data, sigma=sigma, condition="raw",
                             fixed=fixed, gauge=False)

    def chi2_of(p, vec):
        th = ph.Theta(**p.full_theta(vec))
        with torch.no_grad():
            out = ph.forward(nu, th, exact_mie=True)
        if not bool(out["valid"].all()):
            return 1e18
        r = p.target - out["A_app"].numpy()
        return float(r @ r / p.sigma_eff**2)

    rng = np.random.default_rng(job["seed"])
    deadline = job.get("deadline")

    # lambdas to solve: the best grid point, and the second basin with its
    # neighbours. Solved nearest-to-second first so warm starts flow outward.
    basin2 = [job["second"]] + sorted(job["neighbours"],
                                      key=lambda L: abs(L - job["second"]))
    todo = [job["best"]] + basin2

    solved, timed_out = {}, False
    for lam in todo:
        if deadline and time.perf_counter() > deadline:
            timed_out = True
            break
        p = problem({"a_um": lam * a_true})
        names = p.free_names
        bounds = [p.bounds[n] for n in names]
        ridge = {"f_beta": F_BETA_TRUE, "n_inf": 1.0 + 0.4 / lam, "phi": PHI_TRUE,
                 "amplitude": 1.0 / lam, "baseline_offset": 0.0, "baseline_slope": 0.0}
        truth_pt = {**ridge, "n_inf": N_INF_TRUE, "amplitude": 1.0}
        starts = [[ridge[n] for n in names], [truth_pt[n] for n in names]]
        # the plan's extra start: E1d's stored best fit, baselines at 0
        sf = {k: v for k, v in (job.get("stored_fit") or {}).items() if v is not None}
        if sf:
            stored_pt = {**ridge, **sf, "baseline_offset": 0.0, "baseline_slope": 0.0}
            starts.append([stored_pt[n] for n in names])
        # warm starts from neighbours already solved in this basin
        for L, got in solved.items():
            if abs(L - lam) <= 0.08:
                starts.append([dict(zip(got["names"], got["x"]))[n] for n in names])
        lo = np.array([b[0] for b in bounds])
        hi = np.array([b[1] for b in bounds])
        while len(starts) < N_STARTS:
            starts.append(list(np.clip(np.array(starts[0]) +
                                       rng.normal(0, 0.15, lo.size) * (hi - lo), lo, hi)))
        best, bx = np.inf, None
        for s0 in starts:
            r = minimize(lambda v: chi2_of(p, v), np.clip(s0, lo, hi),
                         method="L-BFGS-B", bounds=bounds,
                         options={"maxiter": 2000, "maxfun": 20000, "eps": 1e-7})
            if r.fun < best:
                best, bx = float(r.fun), list(r.x)
        solved[lam] = {"chi2": best, "x": bx, "names": list(names),
                       "params": dict(zip(names, bx))}

    # free-a refits, one from each solved lambda
    pf = problem({})
    fnames = pf.free_names
    fbounds = [pf.bounds[n] for n in fnames]
    refits = {}
    for lam, got in solved.items():
        if deadline and time.perf_counter() > deadline:
            timed_out = True
            break
        d = dict(zip(got["names"], got["x"]))
        d["a_um"] = lam * a_true
        s0 = np.clip([d[n] for n in fnames], [b[0] for b in fbounds],
                     [b[1] for b in fbounds])
        r = minimize(lambda v: chi2_of(pf, v), s0, method="L-BFGS-B",
                     bounds=fbounds, options={"maxiter": 4000, "maxfun": 40000,
                                              "eps": 1e-7})
        fit = dict(zip(fnames, list(r.x)))
        full = pf.full_theta(list(r.x))
        refits[lam] = {
            "chi2": float(r.fun),
            "params": {k: float(full[k]) for k in PARAMS},
            "on_bound": on_bounds({k: float(full[k]) for k in PARAMS}, pf.bounds),
            "bias": float(full["a_um"]) / a_true - 1.0,
            "from_basin": "best" if lam == job["best"] else "second",
        }

    ms.assert_generators_not_in_fit(guard_before, dict(ms.GENERATOR_CALLS))

    out = {k: job[k] for k in ("kind", "label", "seed", "arm", "level", "a_um",
                               "best", "second", "neighbours",
                               "stored_chi2_at_second", "stored_delta",
                               "stored_bias")}
    out["e1d_seed"] = job.get("e1d_seed")
    out["solved"] = {str(k): {"chi2": v["chi2"], "params": v["params"]}
                     for k, v in solved.items()}
    out["refits"] = {str(k): v for k, v in refits.items()}
    out["timed_out"] = timed_out
    out["wall_s"] = round(time.perf_counter() - t0, 1)
    return _decide(out)


def _decide(out: dict) -> dict:
    """Apply the reproduction control and the outcome rule to one solved case."""
    refits = out["refits"]
    best_key = str(out["best"])
    repro = refits.get(best_key)
    second_refits = {k: v for k, v in refits.items()
                     if v["from_basin"] == "second"}

    if not repro or not second_refits:
        out["reproduction"] = {"ran": False}
        out["outcome"] = "INCONCLUSIVE"
        out["outcome_reason"] = "the run was capped before both basins were refitted"
        return out

    if out["stored_delta"] is None:            # the controls have no stored delta
        delta = repro["chi2"]
        repro_ok = True
        out["reproduction"] = {"ran": True, "applies": False,
                               "note": "control: no stored delta, so the refit from "
                                       "the recorded best lambda IS the reference"}
    else:
        d_rel = (repro["chi2"] - out["stored_delta"]) / out["stored_delta"]
        b_pts = abs(100 * (repro["bias"] - out["stored_bias"]))
        repro_ok = bool(d_rel <= REPRO_DELTA_FRAC and b_pts <= REPRO_B_POINTS)
        delta = min(out["stored_delta"], repro["chi2"])
        out["reproduction"] = {
            "ran": True, "applies": True, "passes": repro_ok,
            "refit_chi2": repro["chi2"], "stored_delta": out["stored_delta"],
            "delta_relative_excess": d_rel, "tolerance": REPRO_DELTA_FRAC,
            "refit_bias": repro["bias"], "stored_bias": out["stored_bias"],
            "bias_difference_points": b_pts, "bias_tolerance": REPRO_B_POINTS,
            "delta_used": delta,
        }

    k2 = min(second_refits, key=lambda k: second_refits[k]["chi2"])
    chi2_2 = second_refits[k2]["chi2"]
    resolved_second = out["solved"].get(str(out["second"]), {}).get("chi2", np.inf)

    out["chi2_second"] = chi2_2
    out["delta_used"] = delta
    out["best_second_basin_lambda"] = k2
    out["second_basin_bias"] = second_refits[k2]["bias"]
    out["second_basin_params"] = second_refits[k2]["params"]
    out["second_basin_on_bound"] = second_refits[k2]["on_bound"]
    out["second_lambda_resolved_chi2"] = resolved_second
    out["second_lambda_reproduced"] = bool(
        resolved_second <= REPRO_SLACK * out["stored_chi2_at_second"])
    out["outcome"] = classify(chi2_2, delta, resolved_second,
                              out["stored_chi2_at_second"], repro_ok)
    out["outcome_reason"] = (
        f"chi2_2 {chi2_2:.1f} vs delta {delta:.1f}, difference "
        f"{chi2_2 - delta:+.1f} against +/-{TIE}; second-lambda re-solve "
        f"{resolved_second:.1f} vs stored {out['stored_chi2_at_second']:.1f}; "
        f"reproduction {'ok' if repro_ok else 'FAILED'}")
    return out


# --------------------------------------------------------------------------
def _smoke() -> None:
    """Time one fixed-lambda solve and one refit, and project the whole run."""
    jobs = load_jobs()
    job = next(j for j in jobs if j["e1d_seed"] == 990005)   # P 5 % at 4 um
    probe = {**job, "neighbours": [], "second": job["second"]}
    t0 = time.perf_counter()
    r = _solve_case({**probe, "best": job["best"]})
    wall = time.perf_counter() - t0
    n_solves = len(r["solved"])
    per = wall / max(1, n_solves)
    all_jobs = load_jobs() + control_jobs()
    total_solves = sum(1 + 1 + len(j["neighbours"]) for j in all_jobs)
    rounds = int(np.ceil(len(all_jobs) / N_WORKERS))
    slowest = max(1 + 1 + len(j["neighbours"]) for j in all_jobs)
    # `per` already covers one lambda solve AND its refit, since the probe did
    # one refit per solve; multiplying by 2 again would double-count
    proj_h = rounds * slowest * per / 3600
    print(f"smoke: {n_solves} lambda solves + {len(r['refits'])} refits in "
          f"{wall:.1f} s -> {per:.1f} s per lambda (solve+refit)")
    print(f"  {len(all_jobs)} jobs, {total_solves} lambda solves in total, "
          f"{rounds} round(s) of <= {N_WORKERS} workers, slowest job "
          f"{slowest} lambdas")
    print(f"  PROJECTION {proj_h:.3f} h against the {BUDGET_H} h cap")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "smoke.json").write_text(json.dumps(
        {"wall_s": wall, "lambda_solves": n_solves, "per_lambda_s": per,
         "projected_h": proj_h, "budget_h": BUDGET_H,
         "within_budget": bool(proj_h <= BUDGET_H)}, indent=2) + "\n")
    if proj_h > BUDGET_H:
        raise SystemExit(f"projected {proj_h:.3f} h over the {BUDGET_H} h cap; "
                         "stopping and reporting (request 06, task 2)")
    print("  within budget")


def _run() -> None:
    jobs = load_jobs() + control_jobs()
    OUT.mkdir(parents=True, exist_ok=True)
    stream = OUT / "cases.jsonl"
    t0 = time.perf_counter()
    # The 0.5 h cap covers the smoke too (request 06, Budget), so the run gets
    # what the smoke left, not a fresh 0.5 h.
    smoke_h = 0.0
    smoke_file = OUT / "smoke.json"
    if smoke_file.exists():
        smoke_h = json.loads(smoke_file.read_text())["wall_s"] / 3600.0
    remaining_h = BUDGET_H - smoke_h
    print(f"budget {BUDGET_H} h, smoke used {smoke_h:.3f} h, "
          f"this run gets {remaining_h:.3f} h", flush=True)
    # the cap acts inside a case, between lambda solves and before each refit,
    # so the pool always ends normally and Run.__exit__ writes run.json
    deadline = t0 + remaining_h * 3600
    jobs = [{**j, "deadline": deadline} for j in jobs]

    with Run("e1d_x1", "second_basin", config={
            "purpose": "refit four E1d cases from their second basin "
                       "(EXPERIMENTS.md -> E1d extra analysis x1; Chris approved "
                       "2026-12-02 'Yes, refit them')",
            "labelled_extra": True,
            "changes_e1d_verdicts": False,
            "case_seeds": CASE_SEEDS, "seed_base": SEED_BASE,
            "tie_window": TIE, "repro_slack": REPRO_SLACK,
            "reproduction_tolerances": {"delta_relative": REPRO_DELTA_FRAC,
                                        "bias_points": REPRO_B_POINTS},
            "budget_h": BUDGET_H, "smoke_h": smoke_h,
            "budget_remaining_for_this_run_h": remaining_h,
            "workers": N_WORKERS,
            "threads_per_worker": 1,
            "fit_setup": "copied from scripts/e1d_misspec.py::_fit_case, "
                         "gauge=False, exact Mie, 8 starts, L-BFGS-B",
            "jobs": [{k: v for k, v in j.items() if k != "deadline"} for j in jobs],
    }) as run:
        ctx = mp.get_context("spawn")
        res = []
        with ctx.Pool(min(N_WORKERS, len(jobs))) as pool:
            for r in pool.imap_unordered(_solve_case, jobs):
                res.append(r)
                with open(stream, "a") as fh:
                    fh.write(json.dumps(r) + "\n")
                print(f"  {len(res)}/{len(jobs)}  {r['label']:>18}  "
                      f"{r['outcome']:>12}  {r['wall_s']:6.1f} s"
                      f"{'  CAPPED' if r['timed_out'] else ''}", flush=True)

        cases = [r for r in res if r["kind"] == "case"]
        ctrls = {r["label"]: r for r in res if r["kind"] == "control"}
        pos_ok = (ctrls.get("positive", {}).get("outcome") == "SWITCH"
                  and abs(ctrls.get("positive", {}).get("second_basin_bias", 9)) < 0.005
                  and ctrls.get("positive", {}).get("chi2_second", 9) < 0.01)
        neg_ok = ctrls.get("negative", {}).get("outcome") != "SWITCH"
        result = {
            "CONTROLS_PASS": bool(pos_ok and neg_ok),
            "positive": {"passes": bool(pos_ok),
                         "requires": "SWITCH with |b| < 0.5 % and delta < 0.01",
                         "outcome": ctrls.get("positive", {}).get("outcome"),
                         "bias": ctrls.get("positive", {}).get("second_basin_bias"),
                         "chi2_second": ctrls.get("positive", {}).get("chi2_second")},
            "negative": {"passes": bool(neg_ok),
                         "requires": "must not report SWITCH (TIE is allowed)",
                         "outcome": ctrls.get("negative", {}).get("outcome")},
            "cases": [{"label": c["label"], "e1d_seed": c["e1d_seed"],
                       "outcome": c["outcome"], "reason": c["outcome_reason"],
                       "stored_bias": c["stored_bias"],
                       "second_basin_bias": c.get("second_basin_bias"),
                       "delta_used": c.get("delta_used"),
                       "chi2_second": c.get("chi2_second"),
                       "reproduction": c.get("reproduction"),
                       "second_lambda_reproduced": c.get("second_lambda_reproduced"),
                       "on_bound": c.get("second_basin_on_bound"),
                       "timed_out": c["timed_out"]}
                      for c in sorted(cases, key=lambda c: CASE_SEEDS.index(c["e1d_seed"]))],
            "wall_h": round((time.perf_counter() - t0) / 3600, 4),
            "smoke_h": round(smoke_h, 4),
            "budget_h": BUDGET_H,
            "note": "a labelled extra. E1d's cases.json and verdict.json are "
                    "unchanged; nothing under results/e1d/ was written.",
        }
        (OUT / "result.json").write_text(json.dumps(result, indent=2) + "\n")
        run.notes["CONTROLS_PASS"] = result["CONTROLS_PASS"]
        run.notes["outcomes"] = {c["label"]: c["outcome"] for c in result["cases"]}
        run.notes["wall_h"] = result["wall_h"]
        run.notes["smoke_h"] = smoke_h
        run.notes["total_x1_h"] = round(smoke_h + result["wall_h"], 4)
        run.notes["within_budget"] = bool(smoke_h + result["wall_h"] <= BUDGET_H)

    print(f"\ncontrols: positive {'PASS' if pos_ok else 'FAIL'}, "
          f"negative {'PASS' if neg_ok else 'FAIL'}")
    for c in result["cases"]:
        b2 = c["second_basin_bias"]
        print(f"  {c['label']:>18}  {c['outcome']:>12}  "
              f"stored b {100*c['stored_bias']:+7.2f} %  "
              f"second basin b {100*b2:+7.2f} %" if b2 is not None else
              f"  {c['label']:>18}  {c['outcome']:>12}")
    print(f"wall {result['wall_h']:.3f} h of {BUDGET_H} h")


def main() -> None:
    # hard assignment before the pool starts (request 06, task 1)
    for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[v] = "1"
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["smoke", "run"])
    args = ap.parse_args()
    if args.mode == "smoke":
        _smoke()
    else:
        _run()


if __name__ == "__main__":
    main()
