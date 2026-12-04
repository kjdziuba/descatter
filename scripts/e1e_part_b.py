"""E1e Part B: does exact Mie still break the ridge in paraffin?

docs/EXPERIMENTS.md -> E1e -> "Part B" (APPROVED, Chris 2026-12-04, "do both,
cheap checks and expensive runs too"). Request:
comms/2026-12-04_mac_to_watford_09.md.

E1c found that exact Mie breaks ADA's size-index ridge in air. In paraffin the
contrast n_inf - n_m is roughly six times smaller, ADA becomes far more
accurate (Part A x1: 26-45x closer to exact Mie), and the ridge may come back.
If it does, a radius cannot be had from one spectrum of PCUK2023, and E1c and
E1d do not describe the project's own data.

Three things are done differently from E1c and E1d, each learned from them:
- a wider lambda grid, because the ridge a*(n_inf - n_m) maps n_inf in
  [1.3, 1.6] onto a much wider range of a when the contrast is small;
- a start at the MIRRORED ridge n_inf = n_m - Delta/lambda, because the ADA
  phase is even in n_inf - n_m when k is small;
- a free-a refit from EVERY local minimum of the profile, ends included, with
  no Delta chi^2 cut. E1d refitted only the best grid point and x1 found one
  wrong radius and three untested basins as a result.

Run:  .venv/bin/python -m scripts.e1e_part_b {smoke,controls,main}
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
import time

import numpy as np

from descatter.provenance import REPO_ROOT, Run

OUT = REPO_ROOT / "results" / "e1e_part_b"

N_M = 1.44
DELTAS = [-0.04, 0.02, 0.06, 0.10]
PRIMARY_DELTA = 0.06
RADII = [3.0, 3.5, 4.0]
F_BETA_TRUE, PHI_TRUE = 0.1, 0.20
#: arm M: data at n_m = 1.44, fitted with a wrong wax index
M_WRONG_NM = [1.42, 1.46]

#: wider than E1c's, for the small-contrast ridge
LAMBDAS = [0.4, 0.5, 2 / 3, 0.75, 0.85, 0.9, 0.95, 1.0, 1.05, 1.1, 1.2,
           4 / 3, 1.5, 1.75, 2.0]
N_STARTS = 10
#: Chris chose 18 on 2026-12-04 (request 09 amendment), so main's 18
#: jobs run in a single round. Nothing else about the design changes.
N_WORKERS = 18
SEED_BASE = 995000

CHI2_90 = 2.706
#: 364 points, 7 parameters -> 357 dof (E1d's rule)
DELTA_CRIT = 45.8
TISSUE_SNR = 295.0
WAX_CUT = (1340.0, 1490.0)
BUDGET_H = 3.0

PARAMS = ("f_beta", "a_um", "n_inf", "phi", "amplitude",
          "baseline_offset", "baseline_slope")


# --------------------------------------------------------------------------
# pure helpers, unit-tested without running a fit
# --------------------------------------------------------------------------
def local_minima(chi2: list[float]) -> list[int]:
    """Indices of every local minimum of the profile, the two ends included.

    An end counts when it is no higher than its single neighbour. Plateaus are
    reported at their first index, so a flat profile does not return every
    point. E1d's "refit the best grid point only" is what this replaces.
    """
    c = list(chi2)
    n = len(c)
    if n == 0:
        return []
    if n == 1:
        return [0]
    # Collapse runs of exactly equal values first, so a plateau yields ONE
    # index rather than one per point. A returned ridge is a flat profile, so
    # the naive rule would fire a refit at nearly every lambda in exactly the
    # case this experiment is looking for.
    runs: list[tuple[int, float]] = []
    i = 0
    while i < n:
        j = i
        while j + 1 < n and c[j + 1] == c[i]:
            j += 1
        runs.append((i, c[i]))
        i = j + 1
    out = []
    for r, (idx, val) in enumerate(runs):
        left_ok = r == 0 or runs[r - 1][1] > val
        right_ok = r == len(runs) - 1 or runs[r + 1][1] > val
        if left_ok and right_ok:
            out.append(idx)
    return out


def classify_ridge(lambdas: list[float], dchi2: list[float],
                   best_refit_a: float, a_true: float) -> str:
    """RETURNS / BROKEN / PARTIAL, exactly as EXPERIMENTS.md -> Part B says.

    - RETURNS: Delta chi^2 < 2.706 at every lambda in [2/3, 4/3]. No radius
      from one spectrum.
    - BROKEN: every lambda with Delta chi^2 <= 2.706 lies in [0.9, 1.1], and
      the lowest refit is within 1 % of a_true.
    - PARTIAL: anything else.
    """
    inner = [d for L, d in zip(lambdas, dchi2) if 2 / 3 - 1e-9 <= L <= 4 / 3 + 1e-9]
    if inner and all(d < CHI2_90 for d in inner):
        return "RETURNS"
    flat = [L for L, d in zip(lambdas, dchi2) if d <= CHI2_90]
    within = flat and all(0.9 - 1e-9 <= L <= 1.1 + 1e-9 for L in flat)
    close = abs(best_refit_a / a_true - 1.0) <= 0.01
    if within and close:
        return "BROKEN"
    return "PARTIAL"


def classify_arm_m(bias: float, delta: float) -> str:
    """E1d's per-radius classes at |b| <= 10 % and delta_crit = 45.8."""
    if abs(bias) <= 0.10:
        return "ROBUST"
    return "FLAGGED" if delta >= DELTA_CRIT else "SILENT"


def snr10(lambdas: list[float], dchi2: list[float]) -> float | None:
    """E1c's SNR10 = 295 * sqrt(2.706 / min(dchi2(0.9), dchi2(1.1)))."""
    def at(target):
        i = int(np.argmin([abs(L - target) for L in lambdas]))
        return dchi2[i] if abs(lambdas[i] - target) < 1e-6 else None

    lo, hi = at(0.9), at(1.1)
    vals = [v for v in (lo, hi) if v is not None and v > 0]
    if not vals:
        return None
    return float(TISSUE_SNR * np.sqrt(CHI2_90 / min(vals)))


# --------------------------------------------------------------------------
def _window(nu):
    import torch

    keep = ~((nu >= WAX_CUT[0]) & (nu <= WAX_CUT[1]))
    return keep if torch is not None else keep


def _solve_case(job: dict) -> dict:
    """One case: the whole lambda profile, then refits from every local min."""
    import torch
    from scipy.optimize import minimize

    torch.set_num_threads(1)
    from descatter import infer_e1 as inf
    from descatter import medium as md
    from descatter import physics as ph

    t0 = time.perf_counter()
    a_true = job["a_um"]
    n_m_data, n_m_fit = job["n_m_data"], job["n_m_fit"]
    n_inf_true = job["n_inf_true"]
    exact = job.get("exact_mie", True)
    full_window = job.get("full_window", False)

    nu = ph.wavenumber_grid()
    keep = torch.ones_like(nu, dtype=torch.bool) if full_window else _window(nu)
    sigma = ph.sigma_for_radius(a_true)
    sel = keep.numpy()

    truth = ph.Theta(f_beta=F_BETA_TRUE, a_um=a_true, n_inf=n_inf_true,
                     phi=PHI_TRUE, amplitude=1.0)
    with torch.no_grad():
        data = md.forward_medium(nu, truth, n_m=n_m_data,
                                 exact_mie=exact)["A_app"].numpy()

    def problem(fixed):
        return inf.E1Problem(nu=nu, data=data, sigma=sigma, condition="raw",
                             fixed=fixed, gauge=False)

    def chi2_of(p, vec):
        th = ph.Theta(**p.full_theta(vec))
        with torch.no_grad():
            out = md.forward_medium(nu, th, n_m=n_m_fit, exact_mie=exact)
        if not bool(out["valid"].all()):
            return 1e18
        r = (p.target - out["A_app"].numpy())[sel]
        return float(r @ r / sigma**2)

    rng = np.random.default_rng(job["seed"])
    deadline = job.get("deadline")
    solved, warm, timed_out = {}, {}, False
    delta_true = n_inf_true - n_m_data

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
        # the in-medium ridge, and its mirror: the ADA phase is even in
        # n_inf - n_m when k is small, so a sign-flipped optimum is expected
        ridge = {**base, "n_inf": n_m_fit + delta_true / lam, "amplitude": 1.0 / lam}
        mirror = {**base, "n_inf": n_m_fit - delta_true / lam, "amplitude": 1.0 / lam}
        truth_pt = {**base, "n_inf": n_inf_true, "amplitude": 1.0}
        starts = []
        for d in (ridge, mirror, truth_pt):
            starts.append(list(np.clip([d[n] for n in names], lo, hi)))
        if warm:
            nearest = min(warm, key=lambda L: abs(L - lam))
            starts.append(list(warm[nearest]))
        while len(starts) < N_STARTS:
            starts.append(list(np.clip(np.array(starts[0])
                                       + rng.normal(0, 0.15, lo.size) * (hi - lo),
                                       lo, hi)))

        best, bx = np.inf, None
        for s0 in starts:
            r = minimize(lambda v: chi2_of(p, v), np.clip(s0, lo, hi),
                         method="L-BFGS-B", bounds=bounds,
                         options={"maxiter": 2000, "maxfun": 20000, "eps": 1e-7})
            if r.fun < best:
                best, bx = float(r.fun), list(r.x)
        warm[lam] = bx
        full = p.full_theta(bx)
        solved[lam] = {
            "chi2": best,
            "params": {k: float(full[k]) for k in PARAMS},
            "on_bound": _on_bound({k: float(full[k]) for k in PARAMS}, p.bounds),
            "x": bx, "names": list(names),
        }

    lams = sorted(solved)
    curve = [solved[L]["chi2"] for L in lams]

    # free-a refit from EVERY local minimum, ends included, no cut
    refits = []
    if curve:
        pf = problem({})
        fnames = pf.free_names
        fb = [pf.bounds[n] for n in fnames]
        for i in local_minima(curve):
            if deadline and time.perf_counter() > deadline:
                timed_out = True
                break
            L = lams[i]
            d = dict(solved[L]["params"])
            d["a_um"] = L * a_true
            s0 = np.clip([d[n] for n in fnames],
                         [b[0] for b in fb], [b[1] for b in fb])
            r = minimize(lambda v: chi2_of(pf, v), s0, method="L-BFGS-B",
                         bounds=fb, options={"maxiter": 4000, "maxfun": 40000,
                                             "eps": 1e-7})
            full = pf.full_theta(list(r.x))
            vals = {k: float(full[k]) for k in PARAMS}
            refits.append({
                "from_lambda": L, "chi2": float(r.fun), "params": vals,
                "on_bound": _on_bound(vals, pf.bounds),
                "a_fit_um": vals["a_um"], "bias": vals["a_um"] / a_true - 1.0,
            })

    out = {k: job[k] for k in ("kind", "label", "seed", "a_um", "n_m_data",
                               "n_m_fit", "n_inf_true")}
    out["delta"] = round(delta_true, 6)
    out["lambdas"] = lams
    out["chi2"] = curve
    out["solved"] = {str(L): {k: v for k, v in solved[L].items() if k != "x"}
                     for L in lams}
    out["refits"] = refits
    out["timed_out"] = timed_out
    out["wall_s"] = round(time.perf_counter() - t0, 1)
    return _summarise(out, a_true)


def _on_bound(vals: dict, bounds: dict) -> dict:
    out = {}
    for name, v in vals.items():
        lo, hi = bounds[name]
        tol = max(1e-9, 1e-6 * (hi - lo))
        if abs(v - lo) <= tol:
            out[name] = "lo"
        elif abs(v - hi) <= tol:
            out[name] = "hi"
    return out


def _summarise(out: dict, a_true: float) -> dict:
    curve, lams = out["chi2"], out["lambdas"]
    refits = out["refits"]
    if not curve:
        out["verdict"] = "INCOMPLETE"
        return out
    best_refit = min(refits, key=lambda r: r["chi2"]) if refits else None
    floor = min([min(curve)] + ([best_refit["chi2"]] if best_refit else []))
    dchi2 = [c - floor for c in curve]
    inside = [L for L, d in zip(lams, dchi2) if d <= CHI2_90]
    out["dchi2"] = dchi2
    out["delta"] = out["delta"]
    out["misfit_delta"] = floor
    out["delta_ge_crit"] = bool(floor >= DELTA_CRIT)
    out["interval_lambda"] = [min(inside), max(inside)] if inside else None
    out["interval_contains_1"] = bool(inside and min(inside) <= 1.0 <= max(inside))
    out["SNR10"] = snr10(lams, dchi2)
    out["n_local_minima"] = len(refits)
    if best_refit:
        out["best_refit"] = best_refit
        out["bias"] = best_refit["bias"]
        out["n_inf_fit"] = best_refit["params"]["n_inf"]
        out["f_beta_error"] = best_refit["params"]["f_beta"] - F_BETA_TRUE
        out["active_bounds"] = best_refit["on_bound"]
        out["verdict"] = classify_ridge(lams, dchi2, best_refit["a_fit_um"], a_true)
        out["arm_m_class"] = classify_arm_m(best_refit["bias"], floor)
    else:
        out["verdict"] = "INCOMPLETE"
    return out


def _jobs_main() -> list[dict]:
    jobs, i = [], 0
    for d in DELTAS:
        for a in RADII:
            jobs.append({"kind": "case", "label": f"D{d:+.2f}a{a}", "seed": SEED_BASE + i,
                         "a_um": a, "n_m_data": N_M, "n_m_fit": N_M,
                         "n_inf_true": N_M + d})
            i += 1
    for nm in M_WRONG_NM:
        for a in RADII:
            jobs.append({"kind": "armM", "label": f"M{nm}a{a}", "seed": SEED_BASE + i,
                         "a_um": a, "n_m_data": N_M, "n_m_fit": nm,
                         "n_inf_true": N_M + PRIMARY_DELTA})
            i += 1
    return jobs


def _jobs_controls() -> list[dict]:
    jobs = []
    for j, a in enumerate(RADII):
        jobs.append({"kind": "pos", "label": f"pos_a{a}", "seed": SEED_BASE + 900 + j,
                     "a_um": a, "n_m_data": 1.0, "n_m_fit": 1.0,
                     "n_inf_true": 1.40, "full_window": True})
    for j, d in enumerate((0.06, -0.04)):
        jobs.append({"kind": "neg", "label": f"neg_D{d:+.2f}", "seed": SEED_BASE + 950 + j,
                     "a_um": 3.5, "n_m_data": N_M, "n_m_fit": N_M,
                     "n_inf_true": N_M + d, "exact_mie": False})
    return jobs


def _spent_h() -> dict:
    """Hours already charged to the 3 h cap, read from what the runs wrote.

    The smoke's 0.812 h counts against the cap (request 09 amendment), and so
    do the controls once they have run.
    """
    out = {"smoke_h": 0.0, "controls_h": 0.0}
    sm = OUT / "smoke.json"
    if sm.exists():
        out["smoke_h"] = json.loads(sm.read_text())["wall_s"] / 3600.0
    cj = OUT / "controls" / "run.json"
    if cj.exists():
        out["controls_h"] = json.loads(cj.read_text())["notes"].get("wall_h", 0.0)
    out["total_h"] = out["smoke_h"] + out["controls_h"]
    out["remaining_h"] = BUDGET_H - out["total_h"]
    return out


def _run(jobs, run_id, cap_h, extra_config=None):
    OUT.mkdir(parents=True, exist_ok=True)
    stream = OUT / f"{run_id}_cases.jsonl"
    t0 = time.perf_counter()
    deadline = t0 + cap_h * 3600
    jobs = [{**j, "deadline": deadline} for j in jobs]
    res = []
    with Run("e1e_part_b", run_id, config={
            "lambdas": LAMBDAS, "n_starts": N_STARTS, "n_m": N_M,
            "deltas": DELTAS, "radii": RADII, "arm_m_wrong_nm": M_WRONG_NM,
            "delta_crit": DELTA_CRIT, "window": "364 points, 1340-1490 dropped",
            "seed_base": SEED_BASE, "cap_h": cap_h, "workers": N_WORKERS,
            "refit": "free-a from every local minimum, ends included, no cut",
            "jobs": [{k: v for k, v in j.items() if k != "deadline"} for j in jobs],
            **(extra_config or {})}) as run:
        ctx = mp.get_context("spawn")
        with ctx.Pool(min(N_WORKERS, len(jobs))) as pool:
            for r in pool.imap_unordered(_solve_case, jobs):
                res.append(r)
                with open(stream, "a") as fh:
                    fh.write(json.dumps(r) + "\n")
                print(f"  {len(res)}/{len(jobs)}  {r['label']:>14}  "
                      f"{r.get('verdict','?'):>9}  b="
                      f"{100*r.get('bias', float('nan')):+7.2f}%  "
                      f"{r['wall_s']:6.1f}s{'  CAPPED' if r['timed_out'] else ''}",
                      flush=True)
        wall = time.perf_counter() - t0
        run.notes["wall_h"] = round(wall / 3600, 4)
        run.notes["cases"] = len(res)
        run.notes["verdicts"] = {r["label"]: r.get("verdict") for r in res}
    return res, wall


def main() -> None:
    for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[v] = "1"
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["smoke", "controls", "main", "figure"])
    ap.add_argument("--cap-hours", type=float, default=BUDGET_H)
    args = ap.parse_args()

    if args.mode == "figure":
        _figure()
        return

    if args.mode == "smoke":
        job = {"kind": "case", "label": "smoke", "seed": SEED_BASE + 800,
               "a_um": 3.5, "n_m_data": N_M, "n_m_fit": N_M,
               "n_inf_true": N_M + PRIMARY_DELTA}
        OUT.mkdir(parents=True, exist_ok=True)
        # the smoke writes a run.json like every other run (mac, 2026-12-04):
        # it was the one branch here that did not, so the 0.81 h it costs had
        # no provenance of its own
        t0 = time.perf_counter()
        with Run("e1e_part_b", "smoke", config={
                "purpose": "time one case at the primary contrast and project "
                           "the whole run (request 09, task 2)",
                "case": {k: v for k, v in job.items()},
                "lambdas": LAMBDAS, "n_starts": N_STARTS,
                "window": "364 points, 1340-1490 dropped",
                "workers": 1, "threads_per_worker": 1,
                "budget_h": BUDGET_H}) as smoke_run:
            r = _solve_case(job)
            wall = time.perf_counter() - t0
            smoke_run.notes["wall_s"] = round(wall, 1)
            smoke_run.notes["verdict"] = r["verdict"]
            smoke_run.notes["bias"] = r.get("bias")
            smoke_run.notes["n_local_minima"] = r["n_local_minima"]
        # The control gate in request 09 means controls must PASS before main
        # starts, so they run as separate pools and cannot share a round. The
        # 3 h cap also covers the smoke itself. An earlier version of this
        # lumped all 23 jobs into ceil(23/14) = 2 rounds and ignored the
        # smoke, which understated the total by about half.
        n_ctrl, n_main = len(_jobs_controls()), len(_jobs_main())
        rounds_ctrl = int(np.ceil(n_ctrl / N_WORKERS))
        rounds_main = int(np.ceil(n_main / N_WORKERS))
        rounds = rounds_ctrl + rounds_main
        proj = (1 + rounds) * wall / 3600          # +1 for the smoke already spent
        (OUT / "smoke.json").write_text(json.dumps(
            {"wall_s": wall, "per_lambda_s": wall / max(1, len(r["lambdas"])),
             "n_controls": n_ctrl, "n_main": n_main,
             "rounds_controls": rounds_ctrl, "rounds_main": rounds_main,
             "rounds_total": rounds, "projected_h": proj,
             "budget_h": BUDGET_H, "within_budget": bool(proj <= BUDGET_H),
             "verdict": r["verdict"], "n_local_minima": r["n_local_minima"],
             "bias": r.get("bias")}, indent=2) + "\n")
        print(f"smoke: {len(r['lambdas'])} lambdas + {r['n_local_minima']} refits "
              f"in {wall:.1f} s ({wall/len(r['lambdas']):.1f} s per lambda)")
        print(f"  verdict {r['verdict']}, b {100*r.get('bias', float('nan')):+.2f} %, "
              f"SNR10 {r.get('SNR10')}")
        print(f"  {n_ctrl} controls in {rounds_ctrl} round(s) + {n_main} main in "
              f"{rounds_main} round(s), on {N_WORKERS} workers")
        print(f"  PROJECTION {proj:.2f} h (smoke {wall/3600:.2f} + "
              f"{rounds} x {wall/3600:.2f}) against {BUDGET_H} h")
        if proj > BUDGET_H:
            raise SystemExit(f"projected {proj:.2f} h over the {BUDGET_H} h cap; "
                             "stopping and reporting (request 09, task 2)")
        print("  within budget")
        return

    if args.mode == "controls":
        sp = _spent_h()
        print(f"budget {BUDGET_H} h; smoke spent {sp['smoke_h']:.3f} h; "
              f"controls get {sp['remaining_h']:.3f} h")
        res, wall = _run(_jobs_controls(), "controls", sp["remaining_h"],
                         {"spent_before_h": sp["smoke_h"]})
        _report_controls(res, wall)
        return

    # main: re-project from the CONTROLS' actual wall time, not the smoke's
    # (request 09 amendment). The smoke ran alone; 18 cases at once may each
    # run slower, and that is exactly what the controls measure.
    sp = _spent_h()
    if sp["controls_h"] <= 0:
        raise SystemExit("main needs the controls' run.json; run the controls first")
    ctrl = [json.loads(l) for l in
            (OUT / "controls_cases.jsonl").read_text().splitlines() if l.strip()]
    slowest = max(c["wall_s"] for c in ctrl) / 3600.0
    n_main = len(_jobs_main())
    rounds = int(np.ceil(n_main / N_WORKERS))
    proj_main = rounds * slowest
    total = sp["total_h"] + proj_main

    # The amendment says project from the controls, and the reason given is
    # that the smoke ran alone. But the controls are AIR (positives) and ADA
    # (negatives) cases; main's 18 are paraffin exact-Mie, which is the smoke's
    # case type and the only timing we have for it. If the smoke is slower,
    # a control-only projection understates main -- the opposite of the
    # amendment's worry. So both are computed and the gate uses the larger.
    smoke_based = rounds * sp["smoke_h"]
    total_smoke = sp["total_h"] + smoke_based
    conservative = max(total, total_smoke)
    print(f"re-projection from the controls (not the smoke):")
    print(f"  slowest control case   {slowest:.3f} h")
    print(f"  main {n_main} jobs / {N_WORKERS} workers = {rounds} round(s) "
          f"-> {proj_main:.3f} h")
    print(f"  spent {sp['total_h']:.3f} h (smoke {sp['smoke_h']:.3f} + controls "
          f"{sp['controls_h']:.3f})")
    print(f"  control-based TOTAL {total:.3f} h")
    print(f"  smoke-based   TOTAL {total_smoke:.3f} h  (smoke case "
          f"{sp['smoke_h']:.3f} h; the controls are air/ADA, main is paraffin "
          f"exact Mie)")
    print(f"  GATE uses the larger: {conservative:.3f} h against {BUDGET_H} h")
    (OUT / "main_projection.json").write_text(json.dumps(
        {"slowest_control_case_h": slowest, "rounds": rounds,
         "projected_main_h": proj_main, "spent_h": sp,
         "projected_total_h": total, "budget_h": BUDGET_H,
         "smoke_based_projected_main_h": smoke_based,
         "smoke_based_projected_total_h": total_smoke,
         "gate_total_h": conservative,
         "gate_basis": "the larger of the two. The controls are air (positives) "
                       "and ADA (negatives); main's cases are paraffin exact "
                       "Mie, which is the smoke's type, so a control-only "
                       "projection can understate main.",
         "over_budget": bool(conservative > BUDGET_H),
         "basis": "the controls' actual wall time, as request 09's amendment "
                  "requires; the smoke ran alone and understates a full round"},
        indent=2) + "\n")
    if conservative > BUDGET_H:
        raise SystemExit(f"projected total {conservative:.3f} h over the {BUDGET_H} h cap; "
                         "stopping WITHOUT starting main, and trimming nothing "
                         "(request 09 amendment)")
    print("  within cap, starting main")
    res, wall = _run(_jobs_main(), "main", sp["remaining_h"],
                     {"spent_before_h": sp["total_h"],
                      "reprojection": {"slowest_control_case_h": slowest,
                                       "projected_main_h": proj_main,
                                       "projected_total_h": total}})
    _report_main(res, wall)


def _report_controls(res, wall) -> None:
    import numpy as np

    e1c = json.loads((REPO_ROOT / "results" / "e1c" / "profile.json").read_text())
    stored = {p["a_um"]: p for p in e1c["profiles"] if p["condition"] == "raw"}
    pos_rows, pos_ok = [], True
    for r in [x for x in res if x["kind"] == "pos"]:
        s = stored[r["a_um"]]
        sl, sd = np.asarray(s["lambdas"]), np.asarray(s["dchi2"])
        row = {"a_um": r["a_um"], "verdict": r["verdict"], "per_lambda": []}
        for t in (0.9, 0.95, 1.05, 1.1):
            i = int(np.argmin(np.abs(np.asarray(r["lambdas"]) - t)))
            j = int(np.argmin(np.abs(sl - t)))
            got, want = r["dchi2"][i], float(sd[j])
            excess = (got - want) / want if want > 0 else 0.0
            ok = excess <= 0.001
            pos_ok &= bool(ok)
            row["per_lambda"].append({"lambda": t, "got": got, "e1c": want,
                                      "relative_excess": excess, "passes": bool(ok)})
        row["reproduces_BROKEN"] = r["verdict"] == "BROKEN"
        pos_ok &= bool(row["reproduces_BROKEN"])
        pos_rows.append(row)

    neg_rows, neg_ok = [], True
    for r in [x for x in res if x["kind"] == "neg"]:
        d = r["n_inf_true"] - r["n_m_data"]
        inside = [(L, dc) for L, dc in zip(r["lambdas"], r["dchi2"])
                  if 1.3 <= N_M + d / L <= 1.6 and 0.2 <= 1.0 / L <= 3.0]
        worst = max((dc for _, dc in inside), default=float("nan"))
        ok = bool(inside) and worst < 0.01
        neg_ok &= ok
        neg_rows.append({"delta": round(d, 4), "n_lambdas_inside": len(inside),
                         "worst_dchi2": worst, "passes": ok})

    rep = {"ALL_PASS": bool(pos_ok and neg_ok), "wall_h": round(wall / 3600, 4),
           "positive": {"requires": "at n_m = 1, 441 points: dchi2 at 0.9/0.95/"
                                    "1.05/1.1 not above E1c's stored value by more "
                                    "than 0.1 %, and E1c's BROKEN reproduced",
                        "exercises": "the fit and profile machinery at n_m = 1, "
                                     "not the medium reduction",
                        "would_catch": "a broken profile, optimiser or verdict rule, "
                                       "or a forward model that no longer reduces to "
                                       "E1c's in air",
                        "passes": bool(pos_ok), "rows": pos_rows},
           "negative": {"requires": "ADA for data and fit: dchi2 < 0.01 at every "
                                    "lambda whose ridge point is inside the bounds",
                        "exercises": "the medium ADA path and the optimiser's "
                                     "ability to find the exact in-medium ridge",
                        "would_catch": "a medium ADA that does not have the exact "
                                       "ridge, or an optimiser that cannot follow it",
                        "passes": bool(neg_ok), "rows": neg_rows}}
    (OUT / "controls.json").write_text(json.dumps(rep, indent=2) + "\n")
    print(f"\ncontrols: positive {'PASS' if pos_ok else 'FAIL'}, "
          f"negative {'PASS' if neg_ok else 'FAIL'}  ({wall/3600:.3f} h)")
    for row in pos_rows:
        print(f"  pos a={row['a_um']}: verdict {row['verdict']} "
              f"(BROKEN reproduced: {row['reproduces_BROKEN']})")
        for pl in row["per_lambda"]:
            print(f"     lam {pl['lambda']}: {pl['got']:.4g} vs E1c {pl['e1c']:.4g}"
                  f"  excess {pl['relative_excess']:+.2e}  "
                  f"{'ok' if pl['passes'] else 'FAIL'}")
    for row in neg_rows:
        print(f"  neg D{row['delta']:+.2f}: worst dchi2 {row['worst_dchi2']:.3e} "
              f"over {row['n_lambdas_inside']} lambdas  "
              f"{'ok' if row['passes'] else 'FAIL'}")
    if not rep["ALL_PASS"]:
        raise SystemExit("E1e Part B: a control FAILED; stopping")


def _figure() -> None:
    """The registered profiles: Delta chi^2(lambda) per contrast, and arm M."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    rows = [json.loads(l) for l in
            (OUT / "main_cases.jsonl").read_text().splitlines() if l.strip()]
    cases = [r for r in rows if r["kind"] == "case"]
    armm = [r for r in rows if r["kind"] == "armM"]
    fig, ax = plt.subplots(1, 2, figsize=(12.5, 4.4), constrained_layout=True)
    colours = {3.0: "tab:blue", 3.5: "tab:orange", 4.0: "tab:green"}
    styles = {-0.04: ":", 0.02: "-.", 0.06: "-", 0.10: "--"}
    for r in sorted(cases, key=lambda r: (r["delta"], r["a_um"])):
        ax[0].semilogy(r["lambdas"], np.maximum(r["dchi2"], 1e-12),
                       color=colours[r["a_um"]], ls=styles[round(r["delta"], 2)],
                       lw=1.1,
                       label=f"Δ{r['delta']:+.2f}, a={r['a_um']}" if r["a_um"] == 3.5 else None)
    for r in sorted(armm, key=lambda r: (r["n_m_fit"], r["a_um"])):
        ax[1].semilogy(r["lambdas"], np.maximum(r["dchi2"], 1e-12),
                       color=colours[r["a_um"]],
                       ls="-" if r["n_m_fit"] < 1.44 else "--", lw=1.1,
                       label=f"n_m fit {r['n_m_fit']}, a={r['a_um']}")
    for a, title in zip(ax, ("12 cases: 4 contrasts x 3 radii",
                             "arm M: wrong wax index (true n_m = 1.44)")):
        a.axhline(CHI2_90, color="k", lw=0.8, ls="-")
        a.axvspan(0.9, 1.1, color="0.9", zorder=0)
        a.set_xlabel("λ  =  a / a$_{true}$")
        a.set_title(title, fontsize=10)
        a.legend(fontsize=7, frameon=False, ncol=2)
    ax[0].set_ylabel("Δχ²")
    ax[0].text(0.42, CHI2_90 * 1.6, "Δχ² = 2.706", fontsize=8)
    fig.suptitle("E1e Part B: the size-index ridge in paraffin. Grey band = [0.9, 1.1]; "
                 "every case is BROKEN.", fontsize=10)
    fig.savefig(OUT / "profiles.png", dpi=110)
    plt.close(fig)
    print(f"wrote {OUT / 'profiles.png'}")


def _report_main(res, wall) -> None:
    cases = [r for r in res if r["kind"] == "case"]
    armm = [r for r in res if r["kind"] == "armM"]
    per_delta = {}
    for d in DELTAS:
        sel = sorted([r for r in cases if abs(r["delta"] - d) < 1e-9],
                     key=lambda r: r["a_um"])
        per_delta[f"{d:+.2f}"] = {
            "verdicts": [r["verdict"] for r in sel],
            "bias_pct": [100 * r.get("bias", float("nan")) for r in sel],
            "SNR10": [r.get("SNR10") for r in sel],
            "n_local_minima": [r["n_local_minima"] for r in sel],
        }
    primary = per_delta[f"{PRIMARY_DELTA:+.2f}"]["verdicts"]
    overall = (primary[0] if primary and all(v == primary[0] for v in primary)
               else "mixed across radii")
    verdict = {
        "PRIMARY_DELTA": PRIMARY_DELTA,
        "VERDICT_AT_PRIMARY": overall,
        "per_delta": per_delta,
        "depends_on_unmeasured_contrast": bool(
            len({tuple(v["verdicts"]) for v in per_delta.values()}) > 1),
        "arm_M": [{"n_m_fit": r["n_m_fit"], "a_um": r["a_um"],
                   "class": r.get("arm_m_class"), "bias": r.get("bias"),
                   "delta": r.get("misfit_delta")}
                  for r in sorted(armm, key=lambda r: (r["n_m_fit"], r["a_um"]))],
        "delta_crit": DELTA_CRIT,
        "wall_h": round(wall / 3600, 4),
        "cases": [{k: r.get(k) for k in
                   ("label", "delta", "a_um", "verdict", "bias", "misfit_delta",
                    "delta_ge_crit", "interval_lambda", "interval_contains_1",
                    "SNR10", "n_inf_fit", "f_beta_error", "active_bounds",
                    "n_local_minima", "timed_out")} for r in cases + armm],
    }
    (OUT / "verdict.json").write_text(json.dumps(verdict, indent=2) + "\n")
    print(f"\nE1e Part B at the primary Delta +0.06: {overall.upper()}")
    for k, v in per_delta.items():
        print(f"  Delta {k}: {v['verdicts']}  b {['%+.1f' % x for x in v['bias_pct']]} % "
              f"minima {v['n_local_minima']}")
    print("  arm M:", [(r["n_m_fit"], r["a_um"], r.get("arm_m_class"))
                       for r in sorted(armm, key=lambda r: (r["n_m_fit"], r["a_um"]))])
    print(f"wall {wall/3600:.3f} h")


if __name__ == "__main__":
    main()
