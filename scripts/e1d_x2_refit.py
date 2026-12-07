"""E1d extra analysis x2: do E1d's primary results survive the fixed refit?

docs/EXPERIMENTS.md -> E1d -> "E1d extra analysis x2" (APPROVED, Chris
2026-12-07). Request: comms/2026-12-07_mac_to_watford_11.md.

E1d refitted with L-BFGS-B on chi^2 as a single number. E1e Part B showed that
method can stall in a valley needing several parameters to move together, and
Part C task 0 replaced it with `descatter/refit.py`. So E1d's air numbers are
unchecked, and Part C's comparison with air changed the medium AND the
optimiser at once. This re-runs E1d's 9 primary cases with the fixed refit.

Nothing under `results/e1d/` is edited, and `scripts/e1d_misspec.py`,
`descatter/misspec.py`, `descatter/refit.py` and `physics.py` are all imported
unchanged.

Run:  .venv/bin/python -m scripts.e1d_x2_refit
"""

from __future__ import annotations

import json
import multiprocessing as mp
import os
import time

import numpy as np

from descatter.provenance import REPO_ROOT, Run
from scripts.e1e_part_b import local_minima

OUT = REPO_ROOT / "results" / "e1d_x2"
E1D_CASES = REPO_ROOT / "results" / "e1d" / "cases.json"

PRIMARY = {"P": {"s": 0.10}, "N": {"na": 0.62}, "C": {"q": 0.6, "dn": 0.05}}
RADII = [3.0, 3.5, 4.0]
#: E1d's registered criteria
DELTA_CRIT = 50.3
TIE = 2.706
B_TOL = 0.1
T_CHI2 = 1e-3
NEG_CHI2 = 1e-6
BUDGET_H = 0.5
N_WORKERS = 18
PARAMS = ("f_beta", "a_um", "n_inf", "phi", "amplitude",
          "baseline_offset", "baseline_slope")


def _setup(a_true, arm, level, a_data=None):
    """E1d's data and chi^2 path, unchanged: 441 points, gauge=False."""
    import torch

    from descatter import infer_e1 as inf
    from descatter import physics as ph
    from scripts.e1d_misspec import _generate

    nu = ph.wavenumber_grid()
    sigma = ph.sigma_for_radius(a_true)
    data = _generate(nu, a_data if a_data is not None else a_true, arm, level)
    p = inf.E1Problem(nu=nu, data=data, sigma=sigma, condition="raw",
                      fixed={}, gauge=False)

    def residual(vec):
        th = ph.Theta(**p.full_theta(vec))
        with torch.no_grad():
            out = ph.forward(nu, th, exact_mie=True)
        if not bool(out["valid"].all()):
            return np.full(int(p.target.size), 1e6)
        return (p.target - out["A_app"].numpy()) / p.sigma_eff

    return p, residual


def _truth_vec(p, a_true):
    d = {"f_beta": 0.1, "a_um": a_true, "n_inf": 1.40, "phi": 0.20,
         "amplitude": 1.0, "baseline_offset": 0.0, "baseline_slope": 0.0}
    return [d[n] for n in p.free_names]


def _stored_vec(p, case):
    """E1d's stored best fit. It has no baselines, so they start at 0."""
    d = {"f_beta": case["f_beta_fit"], "a_um": case["a_fit_um"],
         "n_inf": case["n_inf_fit"], "phi": case["phi_fit"],
         "amplitude": case["amplitude_fit"],
         "baseline_offset": 0.0, "baseline_slope": 0.0}
    return [d[n] for n in p.free_names]


def _refit_job(job: dict) -> dict:
    import torch
    from scipy.optimize import least_squares

    torch.set_num_threads(1)
    from descatter import refit as rf

    t0 = time.perf_counter()
    case = job["case"]
    a_true, arm, level = case["a_um"], case["arm"], case["level"]
    p, residual = _setup(a_true, arm, level)
    fn, bd = p.free_names, [p.bounds[n] for n in p.free_names]

    # ---- reproduction control: E1d's parameters with only the baselines resolved
    base = _stored_vec(p, case)
    ib = [fn.index("baseline_offset"), fn.index("baseline_slope")]
    free_b = [bd[i] for i in ib]

    def only_baselines(bvec):
        v = list(base)
        for j, i in enumerate(ib):
            v[i] = bvec[j]
        return residual(v)

    rb = least_squares(only_baselines, [0.0, 0.0],
                       bounds=([b[0] for b in free_b], [b[1] for b in free_b]),
                       method="trf", xtol=1e-15, ftol=1e-15, gtol=1e-15)
    repro_chi2 = float(np.asarray(rb.fun) @ np.asarray(rb.fun))
    stored_delta = case["delta"]
    repro_ok = repro_chi2 <= 1.001 * stored_delta
    repro_lower = (stored_delta - repro_chi2) / stored_delta

    # ---- the starts the plan lists, all with a free
    starts = [("e1d_best_fit", _stored_vec(p, case)),
              ("truth", _truth_vec(p, a_true))]
    lams, dch = case["lambdas"], case["dchi2"]
    for i in local_minima(dch):
        v = _truth_vec(p, a_true)
        v[fn.index("a_um")] = lams[i] * a_true
        starts.append((f"profile_min_lambda_{lams[i]:.4f}", v))

    refits = []
    for name, s0 in starts:
        if job.get("deadline") and time.perf_counter() > job["deadline"]:
            break
        r = rf.refit_free_a(residual, s0, bd)
        full = p.full_theta(list(r.x))
        vals = {k: float(full[k]) for k in PARAMS}
        on_b = {}
        for k in PARAMS:
            lo, hi = p.bounds[k]
            tol = max(1e-9, 1e-6 * (hi - lo))
            if abs(vals[k] - lo) <= tol:
                on_b[k] = "lo"
            elif abs(vals[k] - hi) <= tol:
                on_b[k] = "hi"
        refits.append({"start": name, "chi2": r.chi2, "params": vals,
                       "bias": vals["a_um"] / a_true - 1.0, "on_bound": on_b,
                       "exit_status": r["status"], "message": r["message"],
                       "nfev": r["nfev"]})

    out = {"arm": arm, "level": level, "a_um": a_true, "seed": case["seed"],
           "label": f"{arm}a{a_true}",
           "e1d_delta": stored_delta, "e1d_bias": case["bias"],
           "reproduction": {"chi2": repro_chi2, "e1d_delta": stored_delta,
                            "ratio": repro_chi2 / stored_delta,
                            "passes": bool(repro_ok),
                            "lower_by_fraction": repro_lower,
                            "e1d_baselines_suboptimal": bool(repro_lower > 0.001)},
           "refits": refits,
           "capped": bool(len(refits) < len(starts)),
           "wall_s": round(time.perf_counter() - t0, 1)}

    if refits:
        best = min(refits, key=lambda r: r["chi2"])
        out["best"] = best
        if best["chi2"] < stored_delta - TIE:
            out["outcome"] = "MOVED"
        elif best["chi2"] <= stored_delta + TIE:
            out["outcome"] = "SAME"
        else:
            out["outcome"] = "NOT REACHED"
        if not repro_ok:
            out["outcome"] = "INCONCLUSIVE"
        out["new_bias"] = best["bias"]
        out["new_delta"] = min(best["chi2"], stored_delta)
    else:
        out["outcome"] = "CAPPED"
    return out


def _control_job(job: dict) -> dict:
    """The air positive (+7 %) and the negative, both at one radius."""
    import torch
    from scipy.optimize import minimize

    torch.set_num_threads(1)
    from descatter import refit as rf

    a = job["a_um"]
    if job["kind"] == "pos":
        p, residual = _setup(a, "null_mie", {}, a_data=1.07 * a)
    else:
        p, residual = _setup(a, "null_mie", {})
    fn, bd = p.free_names, [p.bounds[n] for n in p.free_names]
    s0 = _truth_vec(p, a)

    r = rf.refit_free_a(residual, s0, bd)
    b = 100.0 * (r.x[fn.index("a_um")] / a - 1.0)
    out = {"kind": job["kind"], "a_um": a, "fixed_refit": {
        "bias_pct": b, "chi2": r.chi2, "exit_status": r["status"],
        "nfev": r["nfev"], "message": r["message"]}}

    if job["kind"] == "pos":
        out["passes"] = bool(abs(b - 7.0) <= B_TOL and r.chi2 <= T_CHI2)
        # E1d's own L-BFGS-B beside it. Not required to fail; whether it does
        # tells us how likely E1d was to have stalled.
        rl = minimize(lambda v: float(residual(v) @ residual(v)),
                      np.clip(s0, [x[0] for x in bd], [x[1] for x in bd]),
                      method="L-BFGS-B", bounds=bd,
                      options={"maxiter": 4000, "maxfun": 40000, "eps": 1e-7})
        bl = 100.0 * (rl.x[fn.index("a_um")] / a - 1.0)
        out["e1d_lbfgsb"] = {
            "bias_pct": bl, "chi2": float(rl.fun), "nfev": int(rl.nfev),
            "message": str(rl.message),
            "would_pass": bool(abs(bl - 7.0) <= B_TOL and rl.fun <= T_CHI2)}
    else:
        out["passes"] = bool(abs(b) <= B_TOL and r.chi2 <= NEG_CHI2)
    return out


def main() -> None:
    for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[v] = "1"
    cases = json.loads(E1D_CASES.read_text())["cases"]
    primary = [c for c in cases if c["level"] == PRIMARY[c["arm"]]
               and c["a_um"] in RADII]
    assert len(primary) == 9, len(primary)

    t0 = time.perf_counter()
    ctx = mp.get_context("spawn")
    # NOTHING is written into results/ before the Run opens (request 11, task 1)
    with Run("e1d_x2", "refit", config={
            "purpose": "do E1d's primary results survive the fixed refit?",
            "why": "E1d refitted with L-BFGS-B on scalar chi^2, which Part B "
                   "showed can stall; Part C's air comparison therefore changed "
                   "the medium and the optimiser together",
            "cases": [{k: c[k] for k in ("arm", "level", "a_um", "seed")}
                      for c in primary],
            "refit": "descatter.refit.refit_free_a, unchanged from Part C",
            "starts": "E1d's stored best fit (baselines 0), the truth, and every "
                      "local minimum of E1d's stored dchi2 profile; no random starts",
            "window": "E1d's 441 points, gauge=False",
            "delta_crit": DELTA_CRIT, "tie": TIE,
            "budget_h": BUDGET_H, "workers": N_WORKERS}) as run:
        run.add_data_file(E1D_CASES)
        OUT.mkdir(parents=True, exist_ok=True)

        cjobs = ([{"kind": "pos", "a_um": a} for a in RADII]
                 + [{"kind": "neg", "a_um": a} for a in RADII])
        with ctx.Pool(min(N_WORKERS, len(cjobs))) as pool:
            ctrl = list(pool.imap_unordered(_control_job, cjobs))
        pos = [c for c in ctrl if c["kind"] == "pos"]
        neg = [c for c in ctrl if c["kind"] == "neg"]
        pos_ok = all(c["passes"] for c in pos)
        neg_ok = all(c["passes"] for c in neg)
        print(f"controls: positive {'PASS' if pos_ok else 'FAIL'}, "
              f"negative {'PASS' if neg_ok else 'FAIL'}", flush=True)
        for c in sorted(pos, key=lambda c: c["a_um"]):
            f, l = c["fixed_refit"], c["e1d_lbfgsb"]
            print(f"   pos a={c['a_um']}: fixed b {f['bias_pct']:+.3f} % "
                  f"chi2 {f['chi2']:.2e} | E1d L-BFGS-B b {l['bias_pct']:+.3f} % "
                  f"chi2 {l['chi2']:.2e} would_pass {l['would_pass']}", flush=True)
        for c in sorted(neg, key=lambda c: c["a_um"]):
            f = c["fixed_refit"]
            print(f"   neg a={c['a_um']}: b {f['bias_pct']:+.6f} % "
                  f"chi2 {f['chi2']:.2e}", flush=True)
        controls = {"POSITIVE_PASS": bool(pos_ok), "NEGATIVE_PASS": bool(neg_ok),
                    "positive": {"requires": "b = +7.000 +/- 0.1 % and chi2 <= 1e-3",
                                 "exercises": "the fixed refit with air's scales "
                                              "and bounds",
                                 "would_catch": "a refit that cannot move in air, "
                                                "or one broken by E1d's bounds",
                                 "rows": pos},
                    "negative": {"requires": "|b| <= 0.1 points and chi2 <= 1e-6",
                                 "exercises": "the refit on a correct fit",
                                 "would_catch": "a refit that drifts off a right "
                                                "answer",
                                 "rows": neg}}
        (OUT / "controls.json").write_text(json.dumps(controls, indent=2) + "\n")
        run.notes["controls_pass"] = bool(pos_ok and neg_ok)
        if not (pos_ok and neg_ok):
            raise SystemExit("a control FAILED; stopping (request 11, task 2)")

        deadline = t0 + BUDGET_H * 3600
        jobs = [{"case": c, "deadline": deadline} for c in primary]
        with ctx.Pool(min(N_WORKERS, len(jobs))) as pool:
            res = list(pool.imap_unordered(_refit_job, jobs))
        res.sort(key=lambda r: (r["arm"], r["a_um"]))
        for r in res:
            print(f"  {r['label']:>7}: {r['outcome']:>12}  E1d b "
                  f"{100*r['e1d_bias']:+7.2f} % d {r['e1d_delta']:.4g}  ->  "
                  f"b {100*r.get('new_bias', float('nan')):+7.2f} % "
                  f"d {r.get('new_delta', float('nan')):.4g}  "
                  f"repro {'ok' if r['reproduction']['passes'] else 'FAIL'}",
                  flush=True)

        before, after = {}, {}
        for arm in ("P", "N", "C"):
            sel = [r for r in res if r["arm"] == arm]
            for tag, store, bias_k, d_k in (("before", before, "e1d_bias", "e1d_delta"),
                                            ("after", after, "new_bias", "new_delta")):
                bad = [r for r in sel if abs(r.get(bias_k, 0)) > 0.10]
                store[arm] = ("ROBUST" if not bad else
                              "FLAGGED" if all(r.get(d_k, 0) >= DELTA_CRIT for r in bad)
                              else "SILENT")
        ov = lambda c: ("survives" if all(v == "ROBUST" for v in c.values())
                        else "fails silently" if "SILENT" in c.values() else "mixed")
        report = {"controls": controls, "cases": res,
                  "classes_before": before, "classes_after": after,
                  "overall_before": ov(before), "overall_after": ov(after),
                  "classes_changed": {a: before[a] != after[a] for a in before},
                  "delta_crit": DELTA_CRIT,
                  "wall_h": round((time.perf_counter() - t0) / 3600, 4)}
        (OUT / "cases.json").write_text(json.dumps(report, indent=2) + "\n")
        run.notes["outcomes"] = {r["label"]: r["outcome"] for r in res}
        run.notes["classes_after"] = after
        run.notes["wall_h"] = report["wall_h"]

    print(f"\nclasses before {before} -> after {after}")
    print(f"overall {report['overall_before']} -> {report['overall_after']}")
    print(f"wall {report['wall_h']:.3f} h of {BUDGET_H} h")


if __name__ == "__main__":
    main()
