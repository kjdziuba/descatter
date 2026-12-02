"""E1d: does the exact-Mie radius survive model error? (request 05)

docs/EXPERIMENTS.md, E1d (APPROVED 2026-12-01). Design and thresholds are the
mac's, written before any run.

E1c showed the radius is identifiable when the model is exactly right. E1d
puts KNOWN model error into the data and fits E1c's idealised model anyway:
one homogeneous sphere, exact Mie, seven free parameters. It asks whether the
radius is still within +/-10 %, and if not, whether the misfit warns you.

**The generators make data only, once per case.** Every arm is fitted with the
same E1c model, so the fit cost is arm-independent. A guard asserts no
generator is called during a fit.

Run:  OMP_NUM_THREADS=1 .venv/bin/python -m scripts.e1d_misspec MODE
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

OUT = REPO_ROOT / "results" / "e1d"
RADII = [3.0, 3.5, 4.0]
F_BETA_TRUE, N_INF_TRUE, PHI_TRUE = 0.1, 1.40, 0.20
CHI2_90 = 2.706
DELTA_CRIT = 50.3          # E1d: non-central chi2 median reaches the 95th pct of central
N_STARTS = 8
N_WORKERS = 14
BUDGET_H = 5.0            # raised by Chris 2026-12-02
#: already spent on E1d: smoke 0.90 h + controls 1.74 h (mac amendment 2)
SPENT_H = 4.08           # 0.90 smoke + 1.74 controls + 0.32 stopped + 1.12 main
LAMBDAS = sorted(set(np.round(np.linspace(2 / 3, 4 / 3, 20), 10))
                 | {0.9, 0.95, 1.0, 1.05, 1.1})

#: arm -> levels, with the primary level first
ARMS = {
    "P": [{"s": 0.10}, {"s": 0.05}, {"s": 0.20}],
    "N": [{"na": 0.62}, {"na": 0.40}],
    "C": [{"q": 0.6, "dn": 0.05}, {"q": 0.4, "dn": 0.05},
          {"q": 0.8, "dn": 0.05}, {"q": 0.6, "dn": 0.10}],
}
PRIMARY = {"P": {"s": 0.10}, "N": {"na": 0.62}, "C": {"q": 0.6, "dn": 0.05}}


def _truth_nk(nu):
    from descatter import physics as ph

    def kf(w):
        return ph.tissue_k(w, F_BETA_TRUE, 1.0)

    k = kf(nu)
    n = N_INF_TRUE + ph.kk_dn_extended(nu, kf)
    return n.numpy(), k.numpy()


def _generate(nu, a_true, arm, level):
    """Data for one case. The ONLY place a generator is called."""
    import torch

    from descatter import misspec as ms
    from descatter import physics as ph

    n, k = _truth_nk(nu)
    nun = nu.numpy()
    if arm == "P":
        q = ms.qext_polydisperse(nun, a_true, n, k, level["s"])
    elif arm == "N":
        q = ms.qext_na(nun, a_true, n, k, level["na"])
    elif arm == "C":
        q = ms.qext_core_shell(nun, a_true, n, k, level["q"], level["dn"])
    elif arm == "null_mie":                       # E1c's own data, for the controls
        q = ph.qext_mie(nun, a_true, n, k)
    elif arm == "biased":                         # a sphere 10 % larger, mislabelled
        q = ph.qext_mie(nun, a_true * 1.10, n, k)
    elif arm == "ada":                            # E1's ADA model, a known large error
        q = ph.qext_ada(nu, a_true, torch.as_tensor(n, dtype=ph.DTYPE),
                        torch.as_tensor(k, dtype=ph.DTYPE)).numpy()
    else:
        raise ValueError(arm)
    a_app, _ = ph.apparent_absorbance(torch.as_tensor(q, dtype=ph.DTYPE), PHI_TRUE)
    return a_app.numpy()


def _fit_case(job: dict) -> dict:
    """E1c's profile plus a free-a refit, on data generated once up front."""
    import time

    import torch
    from scipy.optimize import minimize

    torch.set_num_threads(1)
    from descatter import infer_e1 as inf
    from descatter import misspec as ms
    from descatter import physics as ph

    _t_case = time.perf_counter()
    a_true, arm, level = job["a_um"], job["arm"], job["level"]
    nu = ph.wavenumber_grid()
    sigma = ph.sigma_for_radius(a_true)
    data = _generate(nu, a_true, arm, level)

    # from here on, nothing may touch a generator
    guard_before = dict(ms.GENERATOR_CALLS)

    def problem(fixed):
        return inf.E1Problem(nu=nu, data=data, sigma=sigma, condition="raw",
                             fixed=fixed, gauge=False)

    def chi2_of(p, vec):
        th = ph.Theta(**p.full_theta(vec))
        with torch.no_grad():
            out = ph.forward(nu, th, exact_mie=True)   # E1c's model, always
        if not bool(out["valid"].all()):
            return 1e18
        r = p.target - out["A_app"].numpy()
        return float(r @ r / p.sigma_eff**2)

    rng = np.random.default_rng(job["seed"])
    results, warm = {}, {}
    for lam in sorted(LAMBDAS, key=lambda L: abs(L - 1.0)):
        p = problem({"a_um": lam * a_true})
        names, bounds = p.free_names, [p.bounds[n] for n in p.free_names]
        ridge = {"f_beta": F_BETA_TRUE, "n_inf": 1.0 + 0.4 / lam, "phi": PHI_TRUE,
                 "amplitude": 1.0 / lam, "baseline_offset": 0.0, "baseline_slope": 0.0}
        truth_pt = {**ridge, "n_inf": N_INF_TRUE, "amplitude": 1.0}
        starts = [[ridge[n] for n in names], [truth_pt[n] for n in names]]
        if warm:
            starts.append(list(warm[min(warm, key=lambda L: abs(L - lam))]))
        lo = np.array([b[0] for b in bounds]); hi = np.array([b[1] for b in bounds])
        while len(starts) < N_STARTS:
            starts.append(list(np.clip(np.array(starts[0]) +
                                       rng.normal(0, 0.15, lo.size) * (hi - lo), lo, hi)))
        best, bx = np.inf, None
        for s0 in starts:
            r = minimize(lambda v: chi2_of(p, v), np.clip(s0, lo, hi), method="L-BFGS-B",
                         bounds=bounds, options={"maxiter": 2000, "maxfun": 20000,
                                                 "eps": 1e-7})
            if r.fun < best:
                best, bx = float(r.fun), list(r.x)
        warm[lam] = bx
        results[lam] = {"chi2": best, "x": bx, "names": list(names)}

    # free-a refit, from the best grid point and from any second minimum below 10
    lams = sorted(results)
    curve = np.array([results[L]["chi2"] for L in lams])
    best_lam = lams[int(np.argmin(curve))]
    rel = curve - curve.min()
    seeds_lam = [best_lam] + [L for L, r in zip(lams, rel)
                              if 0 < r < 10 and abs(L - best_lam) > 0.05]
    pf = problem({})
    fnames, fbounds = pf.free_names, [pf.bounds[n] for n in pf.free_names]
    gbest, gx = np.inf, None
    for L in seeds_lam:
        d = dict(zip(results[L]["names"], results[L]["x"]))
        d["a_um"] = L * a_true
        s0 = np.clip([d[n] for n in fnames], [b[0] for b in fbounds],
                     [b[1] for b in fbounds])
        r = minimize(lambda v: chi2_of(pf, v), s0, method="L-BFGS-B", bounds=fbounds,
                     options={"maxiter": 4000, "maxfun": 40000, "eps": 1e-7})
        if r.fun < gbest:
            gbest, gx = float(r.fun), list(r.x)
    fit = dict(zip(fnames, gx))

    ms.assert_generators_not_in_fit(guard_before, dict(ms.GENERATOR_CALLS))

    # residual at the global best
    with torch.no_grad():
        mod = ph.forward(nu, ph.Theta(**pf.full_theta(gx)), exact_mie=True)["A_app"].numpy()
    resid_sigma = float(np.max(np.abs(pf.target - mod)) / pf.sigma_eff)

    dchi2 = (curve - gbest).tolist()
    inside = [L for L, v in zip(lams, curve - gbest) if v <= CHI2_90]
    interval = [min(inside), max(inside)] if inside else [float("nan")] * 2
    return {
        "arm": arm, "level": level, "a_um": a_true, "seed": job["seed"],
        "bias": fit["a_um"] / a_true - 1.0,
        "a_fit_um": fit["a_um"],
        "delta": gbest, "delta_ge_crit": bool(gbest >= DELTA_CRIT),
        "lambdas": lams, "dchi2": dchi2,
        "interval_lambda": interval,
        "interval_contains_1": bool(inside and interval[0] <= 1.0 <= interval[1]),
        "interval_hits_low_edge": bool(inside and inside[0] == lams[0]),
        "interval_hits_high_edge": bool(inside and inside[-1] == lams[-1]),
        "n_inf_fit": fit["n_inf"], "f_beta_fit": fit["f_beta"],
        "f_beta_error": fit["f_beta"] - F_BETA_TRUE,
        "phi_fit": fit["phi"], "amplitude_fit": fit["amplitude"],
        "max_residual_sigma": resid_sigma,
        "wall_s": round(time.perf_counter() - _t_case, 1),
    }


def _nullgen() -> None:
    """Amendment 2: the null-generator half of E1d's negative control.

    Each generator at its null setting must reproduce E1c's data to <= 0.001
    sigma. Small non-zero settings are reported too, because the exact zeros
    return early and would not exercise the real code path. Only the nulls
    gate. No fits, so this can run beside the main run.
    """
    import torch

    from descatter import misspec as ms
    from descatter import physics as ph
    from descatter.provenance import Run

    nu = ph.wavenumber_grid()
    nun = nu.numpy()
    rows, gate_ok = [], True
    run_ctx = Run("e1d", "nullgen", config={
        "purpose": "the null-generator half of E1d's negative control "
                   "(mac, request 05 amendment 2); amendment 3 asked for a run.json",
        "criterion_sigma": 0.001,
        "radii_um": RADII, "f_beta_true": F_BETA_TRUE,
        "n_inf_true": N_INF_TRUE, "phi_true": PHI_TRUE,
        "gated_settings": {"P": "s=0", "N": "na=0", "C": "dn=0"},
        "reported_not_gated": {"P": "s=1e-6", "N": "na=1e-4", "C": "dn=1e-8"},
        "runs_fits": False})
    run_ctx.__enter__()
    for a in RADII:
        n, k = _truth_nk(nu)
        sigma = ph.sigma_for_radius(a)
        ref, _ = ph.apparent_absorbance(
            torch.as_tensor(ph.qext_mie(nun, a, n, k), dtype=ph.DTYPE), PHI_TRUE)
        ref = ref.numpy()

        def diff(q):
            got, _ = ph.apparent_absorbance(torch.as_tensor(q, dtype=ph.DTYPE), PHI_TRUE)
            return float(np.max(np.abs(got.numpy() - ref)) / sigma)

        cases = [
            ("P", "null  s=0", True, ms.qext_polydisperse(nun, a, n, k, 0.0)),
            ("P", "small s=1e-6", False, ms.qext_polydisperse(nun, a, n, k, 1e-6)),
            ("N", "null  NA=0", True, ms.qext_na(nun, a, n, k, 0.0)),
            ("N", "small NA=1e-4", False, ms.qext_na(nun, a, n, k, 1e-4)),
            ("C", "null  dn=0", True, ms.qext_core_shell(nun, a, n, k, 0.6, 0.0)),
            ("C", "small dn=1e-8", False, ms.qext_core_shell(nun, a, n, k, 0.6, 1e-8)),
        ]
        for arm, tag, gates, q in cases:
            d = diff(q)
            if gates and d > 0.001:
                gate_ok = False
            rows.append({"arm": arm, "setting": tag, "gates": gates, "a_um": a,
                         "max_abs_diff_in_sigma": d, "passes": bool(d <= 0.001)})

    rep = {"criterion": "each generator at its NULL setting reproduces E1c's data to "
                        "<= 0.001 sigma at every point",
           "note": "small non-zero settings are reported as found, not gated: the exact "
                   "zeros return early, so they alone would not exercise the real code",
           "NULL_GATE_PASSES": bool(gate_ok), "rows": rows}
    # its own folder, so results/e1d/controls/run.json is not overwritten
    # (mac, amendment 3)
    out = OUT / "nullgen"
    out.mkdir(parents=True, exist_ok=True)
    (out / "null_generators.json").write_text(json.dumps(rep, indent=2) + "\n")
    print(f"{'arm':>4} {'setting':>14} {'a/um':>5} {'max|diff| / sigma':>18}  gate")
    for r in rows:
        print(f"{r['arm']:>4} {r['setting']:>14} {r['a_um']:5.2f} "
              f"{r['max_abs_diff_in_sigma']:18.3e}  "
              f"{'PASS' if r['passes'] else 'FAIL' if r['gates'] else '(reported)'}")
    run_ctx.notes["NULL_GATE_PASSES"] = bool(gate_ok)
    run_ctx.notes["worst_gated_sigma"] = max(
        (r["max_abs_diff_in_sigma"] for r in rows if r["gates"]), default=None)
    run_ctx.notes["worst_reported_sigma"] = max(
        (r["max_abs_diff_in_sigma"] for r in rows if not r["gates"]), default=None)
    run_ctx.__exit__(None, None, None)
    print(f"\nNULL GATE PASSES: {gate_ok}")


def _all_jobs() -> list[dict]:
    """The full 27-case list, with each case's registered seed.

    The seed is 990000 + i with i the index here, so a case keeps its seed no
    matter which run executes it (mac, amendment 8).
    """
    return [{"arm": arm, "level": lv, "a_um": a, "seed": 990000 + i}
            for i, (arm, lv, a) in enumerate(
                (arm, lv, a) for arm in ARMS for lv in ARMS[arm] for a in RADII)]


def _rest(cap_h: float) -> None:
    """The cases the stopped main run did not reach (mac, amendment 8).

    Runs in rounds of at most N_WORKERS and decides between rounds, never
    inside one, so no case is discarded half-finished -- which is what the
    25 % rule cost us. The cap ends the run normally so `Run.__exit__` writes
    `run.json`; nothing is killed.
    """
    done = []
    src = OUT / "main_cases.jsonl"
    if src.exists():
        done = [json.loads(line) for line in src.read_text().splitlines() if line.strip()]
    done_keys = {(r["arm"], json.dumps(r["level"], sort_keys=True), r["a_um"])
                 for r in done}

    def key(j):
        return (j["arm"], json.dumps(j["level"], sort_keys=True), j["a_um"])

    todo = [j for j in _all_jobs() if key(j) not in done_keys]
    # the 5 primary cases go first, so the registered verdict is reachable even
    # if the cap stops the run early
    prim = [j for j in todo if j["level"] == PRIMARY[j["arm"]]]
    todo = prim + [j for j in todo if j not in prim]
    print(f"{len(done)} cases already finished; {len(todo)} to run "
          f"({len(prim)} primary first), cap {cap_h:.2f} h", flush=True)
    for j in prim:
        print(f"    primary first: {j['arm']} {j['level']} a={j['a_um']} "
              f"seed={j['seed']}", flush=True)

    rounds = [todo[i:i + N_WORKERS] for i in range(0, len(todo), N_WORKERS)]
    stream = OUT / "main_rest_cases.jsonl"
    t0 = time.perf_counter()
    res, skipped = [], []
    with Run("e1d", "main_rest",
             config={"purpose": "the 20 cases the stopped main run did not reach "
                                "(mac, request 05 amendment 8); Chris approved "
                                "6.5 h in total",
                     "cap_hours": cap_h, "already_spent_h": SPENT_H,
                     "workers": N_WORKERS, "no_25pc_stop": True,
                     "primary_dispatched_first": [j["seed"] for j in prim],
                     "cases_already_finished": len(done),
                     "jobs": todo, "lambdas": LAMBDAS, "n_starts": N_STARTS,
                     "radii": RADII, "delta_crit": DELTA_CRIT, "arms": ARMS,
                     "coated_sphere_code": "scattnlay 2.4 (m = n + ik)",
                     "generators_are_data_only": True}) as run:
        ctx = mp.get_context("spawn")
        last_round_s = 0.0
        for ri, batch in enumerate(rounds, 1):
            el = time.perf_counter() - t0
            if ri > 1 and (el + last_round_s) / 3600.0 > cap_h:
                skipped = [j for b in rounds[ri - 1:] for j in b]
                print(f"  CAP: {el/3600:.2f} h done, last round took "
                      f"{last_round_s/3600:.2f} h, so round {ri} would pass "
                      f"{cap_h:.2f} h. Stopping cleanly with {len(skipped)} "
                      f"cases not run.", flush=True)
                break
            rt = time.perf_counter()
            print(f"  round {ri}/{len(rounds)}: {len(batch)} cases on "
                  f"{min(N_WORKERS, len(batch))} workers", flush=True)
            with ctx.Pool(min(N_WORKERS, len(batch))) as pool:
                for i, r in enumerate(pool.imap_unordered(_fit_case, batch), 1):
                    res.append(r)
                    with open(stream, "a") as fh:
                        fh.write(json.dumps(r) + "\n")
                    print(f"    {len(res)}/{len(todo)}  "
                          f"{(time.perf_counter()-t0)/60:.1f} min  "
                          f"{r['arm']} {r['level']} a={r['a_um']} "
                          f"b={100*r['bias']:+.2f}%", flush=True)
            last_round_s = time.perf_counter() - rt
            print(f"  round {ri} took {last_round_s/3600:.2f} h", flush=True)

        wall = time.perf_counter() - t0
        run.notes["cases_run"] = len(res)
        run.notes["cases_not_run"] = [j["seed"] for j in skipped]
        run.notes["wall_h"] = round(wall / 3600, 4)
        run.notes["total_e1d_h"] = round(SPENT_H + wall / 3600, 4)
        run.notes["cap_h"] = cap_h
        run.notes["within_cap"] = bool(wall / 3600 <= cap_h)
        run.notes["stream"] = str(stream)
    print(f"\n{len(res)} cases in {wall/3600:.2f} h; E1d total "
          f"{SPENT_H + wall/3600:.2f} h", flush=True)


def _verdict() -> None:
    """Merge every finished case and write cases.json, verdict.json, profile.png.

    The 27 cases came from two runs -- the one the budget watcher stopped at 7
    and the 20-case run that finished the rest -- so the merge records where
    each case came from (mac, amendment 8). The criteria are exactly as
    registered in docs/EXPERIMENTS.md, E1d.
    """
    sources = {"main_stopped": OUT / "main_cases.jsonl",
               "main_rest": OUT / "main_rest_cases.jsonl"}
    res, provenance = [], {}
    for name, path in sources.items():
        if not path.exists():
            provenance[name] = 0
            continue
        rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
        for r in rows:
            r["from_run"] = name
        res.extend(rows)
        provenance[name] = len(rows)

    planned = _all_jobs()
    seen = {(r["arm"], json.dumps(r["level"], sort_keys=True), r["a_um"]) for r in res}
    missing = [j for j in planned
               if (j["arm"], json.dumps(j["level"], sort_keys=True), j["a_um"]) not in seen]
    (OUT / "cases.json").write_text(json.dumps(
        {"cases_planned": len(planned), "cases_finished": len(res),
         "from_each_run": provenance,
         "missing": [{"arm": j["arm"], "level": j["level"], "a_um": j["a_um"],
                      "seed": j["seed"]} for j in missing],
         "note": "the 27 cases come from two runs: the first was stopped by the "
                 "budget watcher after 7, the second ran the remaining 20. "
                 "Both used identical fit code (git diff over descatter and the "
                 "runner's fit functions is empty); they differ only in the "
                 "thread variables, which were 16 in both, against 1 in the "
                 "smoke and controls, so timings are not comparable.",
         "cases": res}, indent=2) + "\n")

    verdict = {}
    for arm in ARMS:
        prim = [r for r in res if r["arm"] == arm and r["level"] == PRIMARY[arm]]
        radii = sorted(r["a_um"] for r in prim)
        if len(prim) < len(RADII):
            v = "UNDECIDED"
        else:
            bad = [r for r in prim if abs(r["bias"]) > 0.10]
            if not bad:
                v = "ROBUST"
            elif all(r["delta_ge_crit"] for r in bad):
                v = "FLAGGED"
            else:
                v = "SILENT"
        verdict[arm] = {
            "verdict": v, "primary_level": PRIMARY[arm],
            "radii_present": radii,
            "radii_missing": [a for a in RADII if a not in radii],
            "per_radius": [{k: r[k] for k in
                            ("a_um", "bias", "delta", "delta_ge_crit", "n_inf_fit",
                             "amplitude_fit", "f_beta_fit", "f_beta_error",
                             "max_residual_sigma", "from_run")}
                           for r in sorted(prim, key=lambda r: r["a_um"])],
            "non_primary_levels": [
                {"level": r["level"], "a_um": r["a_um"], "bias": r["bias"],
                 "delta": r["delta"], "delta_ge_crit": r["delta_ge_crit"]}
                for r in sorted((x for x in res
                                 if x["arm"] == arm and x["level"] != PRIMARY[arm]),
                                key=lambda r: (str(r["level"]), r["a_um"]))],
        }
    vs = [verdict[a]["verdict"] for a in ARMS]
    if "UNDECIDED" in vs:
        overall = "incomplete: " + ", ".join(
            f"{a} undecided" for a in ARMS if verdict[a]["verdict"] == "UNDECIDED")
    else:
        overall = ("survives" if all(v == "ROBUST" for v in vs)
                   else "fails silently" if "SILENT" in vs else "mixed")
    verdict["OVERALL"] = overall
    verdict["delta_crit"] = DELTA_CRIT
    verdict["criteria"] = {
        "ROBUST": "|b| <= 10 % at all three radii",
        "FLAGGED": "not robust, but every radius with |b| > 10 % has delta >= delta_crit",
        "SILENT": "at least one radius has |b| > 10 % with delta < delta_crit",
        "overall": "survives if all three ROBUST; fails silently if any SILENT; "
                   "else mixed",
    }
    verdict["caveat_on_delta"] = (
        "delta is the best value the optimiser found, so it is an upper limit on "
        "the true minimum. A better optimum would lower it, and in principle "
        "could take a FLAGGED case below delta_crit. The margin is about three "
        "orders of magnitude on every flagged case, so this is remote, but the "
        "FLAGGED verdicts do rest on it (mac, 2026-12-02).")
    verdict["cases_from_each_run"] = provenance
    (OUT / "verdict.json").write_text(json.dumps(verdict, indent=2) + "\n")
    _figure(res)

    print(f"{len(res)} of {len(planned)} cases: " +
          ", ".join(f"{k} {v}" for k, v in provenance.items()))
    if missing:
        print(f"MISSING {len(missing)}: " +
              ", ".join(f"{j['arm']}{j['level']}a{j['a_um']}" for j in missing))
    print(f"\nE1d VERDICT: {overall.upper()}")
    for arm in ARMS:
        d = verdict[arm]
        print(f"  {arm}: {d['verdict']}  (primary {d['primary_level']})")
        for r in d["per_radius"]:
            print(f"     a={r['a_um']:4.2f}  b {r['bias']*100:+7.2f} %  "
                  f"delta {r['delta']:10.3g}  >=crit {str(r['delta_ge_crit']):>5}  "
                  f"n_inf {r['n_inf_fit']:.4f}  amp {r['amplitude_fit']:.3f}  "
                  f"f_beta {r['f_beta_fit']:.4f}  [{r['from_run']}]")


def _run(jobs, run_id, budget_check=False):
    print(f"{len(jobs)} cases on {min(N_WORKERS, len(jobs))} workers", flush=True)
    t0 = time.perf_counter()
    with Run("e1d", run_id,
             config={"lambdas": LAMBDAS, "n_starts": N_STARTS, "radii": RADII,
                     "delta_crit": DELTA_CRIT, "arms": ARMS, "jobs": jobs,
                     "coated_sphere_code": "scattnlay 2.4 (m = n + ik)",
                     "generators_are_data_only": True}) as run:
        ctx = mp.get_context("spawn")
        with ctx.Pool(min(N_WORKERS, len(jobs))) as pool:
            res, ckpt = [], max(1, int(round(0.25 * len(jobs))))
            for i, r in enumerate(pool.imap_unordered(_fit_case, jobs), 1):
                res.append(r)
                print(f"  {i}/{len(jobs)}  {(time.perf_counter()-t0)/60:.1f} min", flush=True)
                # amendment 2: every finished case hits disk immediately, so a
                # stopped run still leaves its evidence
                with open(OUT / f"{run_id}_cases.jsonl", "a") as fh:
                    fh.write(json.dumps(r) + "\n")
                if budget_check and i == ckpt:
                    el = time.perf_counter() - t0
                    rounds = int(np.ceil(len(jobs) / N_WORKERS))
                    slowest = max(c["wall_s"] for c in res) / 3600.0
                    proj_main = rounds * slowest
                    total = SPENT_H + proj_main
                    run.notes["reprojection"] = {
                        "at_case": i, "of": len(jobs), "elapsed_h": el / 3600,
                        "rounds": rounds, "slowest_finished_case_h": slowest,
                        "projected_main_h": proj_main,
                        "already_spent_h": SPENT_H,
                        "projected_total_h": total, "budget_h": BUDGET_H,
                        "over_budget": bool(total > BUDGET_H),
                        "basis": "rounds x slowest finished case, added to time already "
                                 "spent on E1d (mac amendment 2)"}
                    print(f"  RE-PROJECTION at {i}/{len(jobs)}: main {proj_main:.2f} h, "
                          f"+ {SPENT_H} h spent = {total:.2f} h against {BUDGET_H} h",
                          flush=True)
                    if total > BUDGET_H:
                        pool.terminate()
                        raise SystemExit(
                            f"projected total {total:.2f} h over the {BUDGET_H} h "
                            "budget; stopping and reporting")
        run.notes["wall_s"] = round(time.perf_counter() - t0, 1)
    return res, time.perf_counter() - t0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["smoke", "controls", "nullgen", "main", "rest",
                                     "verdict"])
    ap.add_argument("--cap-hours", type=float, default=2.42,
                    help="hard wall-time cap for 'rest' (mac, amendment 8)")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)

    if args.mode == "verdict":
        _verdict()
        return

    if args.mode == "rest":
        _rest(args.cap_hours)
        return

    if args.mode == "nullgen":
        _nullgen()
        return

    if args.mode == "smoke":
        jobs = [{"arm": a, "level": PRIMARY[a], "a_um": 3.5, "seed": 950000 + i}
                for i, a in enumerate(("P", "N", "C"))]
        res, wall = _run(jobs, "smoke")
        per = wall / 1  # three ran in parallel, so wall is the slowest single case
        n_main, n_ctrl = 27, 15
        print(f"\nsmoke: 3 cases in parallel, wall {wall/60:.1f} min "
              f"(slowest single case)")
        for tag, n in (("controls", n_ctrl), ("main", n_main)):
            print(f"  {tag:10s} {n:3d} cases -> {np.ceil(n/N_WORKERS)*per/3600:5.2f} h "
                  f"on {N_WORKERS} workers")
        (OUT / "smoke_projection.json").write_text(json.dumps({
            "wall_s_slowest_case": wall, "per_arm": [{k: r[k] for k in
                ("arm", "bias", "delta", "delta_ge_crit", "max_residual_sigma")}
                for r in res],
            "projected_h": {"controls": float(np.ceil(n_ctrl/N_WORKERS)*per/3600),
                            "main": float(np.ceil(n_main/N_WORKERS)*per/3600)},
            "budget_h": BUDGET_H}, indent=2) + "\n")
        for r in res:
            print(f"  {r['arm']}: bias {r['bias']*100:+.2f} %, delta {r['delta']:.3g}, "
                  f"delta>=crit {r['delta_ge_crit']}")
        return

    if args.mode == "controls":
        jobs = ([{"arm": "null_mie", "level": {"null_of": arm}, "a_um": a,
                  "seed": 960000 + i} for i, (arm, a) in enumerate(
                      (arm, a) for arm in ("P", "N", "C") for a in RADII)]
                + [{"arm": "biased", "level": {}, "a_um": a, "seed": 970000 + i}
                   for i, a in enumerate(RADII)]
                + [{"arm": "ada", "level": {}, "a_um": a, "seed": 980000 + i}
                   for i, a in enumerate(RADII)])
        res, wall = _run(jobs, "controls")
        nul = [r for r in res if r["arm"] == "null_mie"]
        bia = [r for r in res if r["arm"] == "biased"]
        ada = [r for r in res if r["arm"] == "ada"]
        neg_ok = all(abs(r["bias"]) < 0.005 and r["delta"] < 0.01 for r in nul)
        pos1 = all(abs(r["bias"] - 0.10) <= 0.005 for r in bia)
        pos2 = all(r["delta"] >= DELTA_CRIT for r in ada)
        rep = {"NEGATIVE_PASS": bool(neg_ok), "POSITIVE_BIAS_PASS": bool(pos1),
               "POSITIVE_MISFIT_PASS": bool(pos2),
               "ALL_PASS": bool(neg_ok and pos1 and pos2),
               "wall_s": round(wall, 1), "cases": res}
        (OUT / "controls").mkdir(exist_ok=True)
        (OUT / "controls" / "controls.json").write_text(json.dumps(rep, indent=2) + "\n")
        print(f"\nNEGATIVE  (|b|<0.5 %, delta<0.01): {'PASS' if neg_ok else 'FAIL'}  "
              f"worst |b| {max(abs(r['bias']) for r in nul)*100:.3f} %, "
              f"worst delta {max(r['delta'] for r in nul):.2e}")
        print(f"POSITIVE bias (b = +10.0 +/- 0.5 %): {'PASS' if pos1 else 'FAIL'}  "
              f"{[round(r['bias']*100,2) for r in bia]}")
        print(f"POSITIVE misfit (delta >= {DELTA_CRIT}): {'PASS' if pos2 else 'FAIL'}  "
              + str([round(r["delta"], 4) for r in ada]))
        print(f"ALL PASS: {rep['ALL_PASS']}")
        return

    ctrl = json.loads((OUT / "controls" / "controls.json").read_text())
    if not ctrl["ALL_PASS"]:
        raise SystemExit("controls did not pass; the main run must not start")
    jobs = [{"arm": arm, "level": lv, "a_um": a, "seed": 990000 + i}
            for i, (arm, lv, a) in enumerate(
                (arm, lv, a) for arm in ARMS for lv in ARMS[arm] for a in RADII)]
    res, wall = _run(jobs, "main", budget_check=True)
    (OUT / "cases.json").write_text(json.dumps(
        {"wall_s": round(wall, 1), "cases": res}, indent=2) + "\n")

    verdict = {}
    for arm in ARMS:
        prim = [r for r in res if r["arm"] == arm and r["level"] == PRIMARY[arm]]
        bad = [r for r in prim if abs(r["bias"]) > 0.10]
        if not bad:
            v = "ROBUST"
        elif all(r["delta_ge_crit"] for r in bad):
            v = "FLAGGED"
        else:
            v = "SILENT"
        verdict[arm] = {"verdict": v, "primary_level": PRIMARY[arm],
                        "per_radius": [{k: r[k] for k in
                                        ("a_um", "bias", "delta", "delta_ge_crit",
                                         "n_inf_fit", "f_beta_error",
                                         "max_residual_sigma")} for r in prim]}
    vs = [verdict[a]["verdict"] for a in ARMS]
    overall = ("survives" if all(v == "ROBUST" for v in vs)
               else "fails silently" if "SILENT" in vs else "mixed")
    verdict["OVERALL"] = overall
    verdict["delta_crit"] = DELTA_CRIT
    (OUT / "verdict.json").write_text(json.dumps(verdict, indent=2) + "\n")
    _figure(res)
    print(f"\nE1d VERDICT: {overall.upper()}")
    for arm in ARMS:
        print(f"  {arm}: {verdict[arm]['verdict']}")
        for r in verdict[arm]["per_radius"]:
            print(f"     a={r['a_um']:4.2f}  b {r['bias']*100:+7.2f} %  "
                  f"delta {r['delta']:10.3g}  flagged {str(r['delta_ge_crit']):>5}  "
                  f"n_inf {r['n_inf_fit']:.3f}  df_beta {r['f_beta_error']:+.4f}")


def _figure(res) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    arms = list(ARMS)
    fig, ax = plt.subplots(1, 3, figsize=(15, 4.6), constrained_layout=True)
    for j, arm in enumerate(arms):
        for lv in ARMS[arm]:
            sel = sorted([r for r in res if r["arm"] == arm and r["level"] == lv],
                         key=lambda r: r["a_um"])
            if not sel:
                continue
            lab = ",".join(f"{k}={v}" for k, v in lv.items())
            star = "*" if lv == PRIMARY[arm] else ""
            ax[j].plot([r["a_um"] for r in sel], [r["bias"] * 100 for r in sel],
                       "o-" if star else "s--", label=lab + star)
        ax[j].axhspan(-10, 10, color="C2", alpha=0.12, lw=0)
        ax[j].axhline(0, color="k", lw=0.8)
        ax[j].set_xlabel("a$_{true}$ / µm"); ax[j].set_ylabel("radius bias / %")
        ax[j].set_title({"P": "polydispersity", "N": "collection NA",
                         "C": "core-shell"}[arm])
        ax[j].legend(fontsize=7); ax[j].grid(alpha=0.3)
    fig.suptitle("E1d: radius bias from model error (green band ±10 %, * = primary level)")
    fig.savefig(OUT / "profile.png", dpi=120)
    plt.close(fig)


if __name__ == "__main__":
    # Hard assignment, not setdefault (mac, amendment 11). setdefault is a
    # no-op when the variable is already exported, and that is exactly what
    # happened: both E1d main runs were launched from a shell exporting 16, so
    # 14 workers each carried up to 16 BLAS threads -- 435 OS threads on 64
    # cores -- while the smoke and controls ran at 1. Their timings are not
    # comparable as a result. One thread per worker is right here because the
    # parallelism is the worker pool, not the linear algebra.
    for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[v] = "1"
    main()
