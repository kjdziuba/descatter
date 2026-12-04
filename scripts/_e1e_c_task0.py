"""E1e Part C, task 0: prove the fixed refit moves.

The plan's three tests, each at all three radii, with the refit started from
the lambda = 1 profile solution exactly as Part B's refit was:

- T1, a known small offset: Part B's arm M data fitted with n_m = 1.42 and
  1.46. By the exact in-medium symmetry the answer is b = +1.408 % and
  -1.370 % with chi^2 = 0. Required |b - predicted| <= 0.1 points, chi^2 <= 1e-3.
- T2, a known large offset: Part B's primary data generated at 1.07*a_true and
  labelled a_true, so b = +7.0 % with chi^2 = 0. 1.07 is not a grid point.
- T3, no offset: Part B's primary data at a_true. Required |b| <= 0.1 points
  and chi^2 <= 1e-6, so the fix does not push a correct fit off.
- The broken variant, Part B's own L-BFGS-B refit, must FAIL T1.

T1 and T3 reuse Part B's stored lambda = 1 solutions, since their data are
Part B's. T2's data are new, so its lambda = 1 solve is computed here with
Part B's own optimiser and settings, and stored so the test suite can be fast.
"""

from __future__ import annotations

import json
import time

import numpy as np

from descatter.provenance import REPO_ROOT, Run
from scripts.e1e_part_b import F_BETA_TRUE, N_M, N_STARTS, PARAMS, PHI_TRUE, _window

OUT = REPO_ROOT / "results" / "e1e_part_c"
PART_B_CASES = REPO_ROOT / "results" / "e1e_part_b" / "main_cases.jsonl"
FIXTURE = REPO_ROOT / "tests" / "data" / "e1e_t2_lambda1_starts.json"

RADII = [3.0, 3.5, 4.0]
PRIMARY_DELTA = 0.06
T2_FACTOR = 1.07
B_TOL = 0.1
T12_CHI2 = 1e-3
T3_CHI2 = 1e-6


def _pieces(a_true, a_data, n_m_fit, delta=PRIMARY_DELTA):
    """(problem, residual, chi2) for one configuration."""
    import torch

    from descatter import infer_e1 as inf
    from descatter import medium as md
    from descatter import physics as ph

    nu = ph.wavenumber_grid()
    sel = _window(nu).numpy()
    sigma = ph.sigma_for_radius(a_true)
    th = ph.Theta(f_beta=F_BETA_TRUE, a_um=a_data, n_inf=N_M + delta,
                  phi=PHI_TRUE, amplitude=1.0)
    with torch.no_grad():
        data = md.forward_medium(nu, th, n_m=N_M, exact_mie=True)["A_app"].numpy()
    p = inf.E1Problem(nu=nu, data=data, sigma=sigma, condition="raw",
                      fixed={}, gauge=False)

    def residual(vec):
        t = ph.Theta(**p.full_theta(vec))
        with torch.no_grad():
            out = md.forward_medium(nu, t, n_m=n_m_fit, exact_mie=True)
        if not bool(out["valid"].all()):
            return np.full(int(sel.sum()), 1e6)
        return ((p.target - out["A_app"].numpy())[sel]) / sigma

    return p, residual


def solve_lambda1(a_true, a_data, n_m_fit, delta=PRIMARY_DELTA, seed=0) -> dict:
    """Part B's profile solve at lambda = 1, same optimiser and settings."""
    import torch
    from scipy.optimize import minimize

    from descatter import infer_e1 as inf
    from descatter import medium as md
    from descatter import physics as ph

    nu = ph.wavenumber_grid()
    sel = _window(nu).numpy()
    sigma = ph.sigma_for_radius(a_true)
    th = ph.Theta(f_beta=F_BETA_TRUE, a_um=a_data, n_inf=N_M + delta,
                  phi=PHI_TRUE, amplitude=1.0)
    with torch.no_grad():
        data = md.forward_medium(nu, th, n_m=N_M, exact_mie=True)["A_app"].numpy()
    p = inf.E1Problem(nu=nu, data=data, sigma=sigma, condition="raw",
                      fixed={"a_um": a_true}, gauge=False)
    fn, bd = p.free_names, [p.bounds[n] for n in p.free_names]
    lo = np.array([b[0] for b in bd])
    hi = np.array([b[1] for b in bd])

    def chi2(vec):
        t = ph.Theta(**p.full_theta(vec))
        with torch.no_grad():
            out = md.forward_medium(nu, t, n_m=n_m_fit, exact_mie=True)
        if not bool(out["valid"].all()):
            return 1e18
        r = (p.target - out["A_app"].numpy())[sel]
        return float(r @ r / sigma**2)

    base = {"f_beta": F_BETA_TRUE, "phi": PHI_TRUE,
            "baseline_offset": 0.0, "baseline_slope": 0.0}
    starts = [[{**base, "n_inf": N_M + delta, "amplitude": 1.0}[n] for n in fn]]
    rng = np.random.default_rng(seed)
    while len(starts) < N_STARTS:
        starts.append(list(np.clip(np.array(starts[0])
                                   + rng.normal(0, 0.15, lo.size) * (hi - lo), lo, hi)))
    best, bx = np.inf, None
    for s0 in starts:
        r = minimize(chi2, np.clip(s0, lo, hi), method="L-BFGS-B", bounds=bd,
                     options={"maxiter": 2000, "maxfun": 20000, "eps": 1e-7})
        if r.fun < best:
            best, bx = float(r.fun), list(r.x)
    full = p.full_theta(bx)
    return {k: float(full[k]) for k in PARAMS}


def _stored_lambda1(predicate) -> dict:
    rows = [json.loads(l) for l in PART_B_CASES.read_text().splitlines() if l.strip()]
    c = next(x for x in rows if predicate(x))
    return c["solved"]["1.0"]["params"]


def run_task0() -> None:
    from descatter import refit as rf

    OUT.mkdir(parents=True, exist_ok=True)
    FIXTURE.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    rep = {"T1": [], "T2": [], "T3": [], "broken_T1": []}
    t2_starts = {}

    with Run("e1e_part_c", "task0", config={
            "purpose": "prove the fixed refit moves (request 10, task 0)",
            "fix": "descatter.refit.refit_free_a: least_squares on the residual "
                   "vector, trf, 2-point Jacobian, x_scale from the bound spans, "
                   "relative diff_step 1e-6",
            "diagnosis": "Part B's refit did not stall on step size. The optimum "
                         "under a wrong n_m is an exact symmetry point requiring a "
                         "coordinated move in a, n_inf and amplitude; moving a "
                         "alone raises chi^2 from 0.043 to 1357, and in the pure-a "
                         "coordinate the start is already a minimum. A scalar "
                         "quasi-Newton therefore sees nothing to do.",
            "thresholds": {"b_points": B_TOL, "T1_T2_chi2": T12_CHI2,
                           "T3_chi2": T3_CHI2},
            "radii": RADII, "t2_factor": T2_FACTOR}) as run:
        run.add_data_file(PART_B_CASES)

        print("T1: arm M data, wrong n_m", flush=True)
        for n_m_fit in (1.42, 1.46):
            pred = 100.0 * (N_M / n_m_fit - 1.0)
            for a in RADII:
                st = _stored_lambda1(lambda x, nm=n_m_fit, aa=a:
                                     x["kind"] == "armM" and x["n_m_fit"] == nm
                                     and x["a_um"] == aa)
                p, resid = _pieces(a, a, n_m_fit)
                fn = p.free_names
                r = rf.refit_free_a(resid, [st[n] for n in fn],
                                    [p.bounds[n] for n in fn])
                b = 100.0 * (r.x[fn.index("a_um")] / a - 1.0)
                ok = abs(b - pred) <= B_TOL and r.chi2 <= T12_CHI2
                rep["T1"].append({"n_m_fit": n_m_fit, "a_um": a, "b_pct": b,
                                  "predicted_pct": pred, "chi2": r.chi2,
                                  "exit_status": r["status"], "message": r["message"],
                                  "nfev": r["nfev"], "passes": bool(ok)})
                print(f"  n_m {n_m_fit} a={a}: b {b:+.3f} % (pred {pred:+.3f}), "
                      f"chi2 {r.chi2:.3e}, nfev {r['nfev']}  "
                      f"{'PASS' if ok else 'FAIL'}", flush=True)

        print("\nT2: data at 1.07*a_true labelled a_true", flush=True)
        for a in RADII:
            st = solve_lambda1(a, T2_FACTOR * a, N_M)
            t2_starts[f"{a}"] = st
            p, resid = _pieces(a, T2_FACTOR * a, N_M)
            fn = p.free_names
            r = rf.refit_free_a(resid, [st[n] for n in fn], [p.bounds[n] for n in fn])
            b = 100.0 * (r.x[fn.index("a_um")] / a - 1.0)
            ok = abs(b - 100.0 * (T2_FACTOR - 1)) <= B_TOL and r.chi2 <= T12_CHI2
            rep["T2"].append({"a_um": a, "b_pct": b, "predicted_pct": 7.0,
                              "chi2": r.chi2, "exit_status": r["status"],
                              "message": r["message"], "nfev": r["nfev"],
                              "passes": bool(ok)})
            print(f"  a={a}: b {b:+.3f} % (pred +7.000), chi2 {r.chi2:.3e}, "
                  f"nfev {r['nfev']}  {'PASS' if ok else 'FAIL'}", flush=True)

        print("\nT3: data at a_true, no offset", flush=True)
        for a in RADII:
            st = _stored_lambda1(lambda x, aa=a: x["kind"] == "case"
                                 and abs(x["delta"] - PRIMARY_DELTA) < 1e-9
                                 and x["a_um"] == aa)
            p, resid = _pieces(a, a, N_M)
            fn = p.free_names
            r = rf.refit_free_a(resid, [st[n] for n in fn], [p.bounds[n] for n in fn])
            b = 100.0 * (r.x[fn.index("a_um")] / a - 1.0)
            ok = abs(b) <= B_TOL and r.chi2 <= T3_CHI2
            rep["T3"].append({"a_um": a, "b_pct": b, "chi2": r.chi2,
                              "exit_status": r["status"], "message": r["message"],
                              "nfev": r["nfev"], "passes": bool(ok)})
            print(f"  a={a}: b {b:+.6f} %, chi2 {r.chi2:.3e}, nfev {r['nfev']}  "
                  f"{'PASS' if ok else 'FAIL'}", flush=True)

        print("\nBROKEN VARIANT: Part B's refit on T1, must FAIL", flush=True)
        from scipy.optimize import minimize
        for a in RADII:
            st = _stored_lambda1(lambda x, aa=a: x["kind"] == "armM"
                                 and x["n_m_fit"] == 1.42 and x["a_um"] == aa)
            p, resid = _pieces(a, a, 1.42)
            fn = p.free_names
            bd = [p.bounds[n] for n in fn]
            s0 = np.clip([st[n] for n in fn], [b[0] for b in bd], [b[1] for b in bd])
            r = minimize(lambda v: float(resid(v) @ resid(v)), s0,
                         method="L-BFGS-B", bounds=bd,
                         options={"maxiter": 4000, "maxfun": 40000, "eps": 1e-7})
            b = 100.0 * (r.x[fn.index("a_um")] / a - 1.0)
            passes = abs(b - 1.408) <= B_TOL and r.fun <= T12_CHI2
            rep["broken_T1"].append({"a_um": a, "b_pct": b, "chi2": float(r.fun),
                                     "nfev": int(r.nfev), "message": str(r.message),
                                     "passes_T1": bool(passes)})
            print(f"  a={a}: b {b:+.6f} % (needs +1.408), chi2 {r.fun:.3e}, "
                  f"nfev {r.nfev}  -> "
                  f"{'PASSES (BAD)' if passes else 'FAILS as required'}", flush=True)

        all_pass = (all(x["passes"] for x in rep["T1"])
                    and all(x["passes"] for x in rep["T2"])
                    and all(x["passes"] for x in rep["T3"])
                    and not any(x["passes_T1"] for x in rep["broken_T1"]))
        rep["ALL_PASS"] = bool(all_pass)
        rep["wall_h"] = round((time.perf_counter() - t0) / 3600, 4)
        (OUT / "task0.json").write_text(json.dumps(rep, indent=2) + "\n")
        FIXTURE.write_text(json.dumps(
            {"note": "lambda = 1 profile solutions for T2, computed with Part B's "
                     "optimiser and settings by scripts/_e1e_c_task0.py. Stored so "
                     "the T2 unit test does not have to redo a 220 s profile solve.",
             "t2_factor": T2_FACTOR, "n_m": N_M, "delta": PRIMARY_DELTA,
             "starts": t2_starts}, indent=2) + "\n")
        run.notes["ALL_PASS"] = rep["ALL_PASS"]
        run.notes["wall_h"] = rep["wall_h"]

    print(f"\nTASK 0 {'PASSES' if all_pass else 'FAILS'}  "
          f"({rep['wall_h']:.3f} h)")
    if not all_pass:
        raise SystemExit("task 0 failed; nothing else runs (request 10, task 0)")
