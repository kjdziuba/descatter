"""E1e Part E: the likely PCUK2023 geometry (NA 0.5, eps 0.5), and the eps tolerance.

docs/EXPERIMENTS.md -> E1e -> "Part E" (APPROVED, Chris 2026-12-16). Request:
comms/2026-12-16_mac_to_watford_14.md.

Part D's G0 (NA 0.62, eps 0.30) came from the Cary 620. Replies 23 and 24
showed PCUK2023 was taken on a Varian UMA 600, 15x, in transmission, and the
literature gives NA 0.5 for the standard Varian 15x optics. No obscuration is
published for them, so eps = 0.5 is an estimate. G1 = (0.50, 0.50) is outside
every offset Part D tested.

The headline output is the eps tolerance: the largest tested |delta eps| that
stays ROBUST, per sign.

**This script carries its own geometry table, output path, seeds and budget.**
`scripts/e1e_part_d.py` holds module-level GEOMETRIES, OUT, SEED_BASE and
BUDGET_H, so importing its case solver would silently use Part D's values and
could write into results/e1e_part_d/. Only pure helpers are imported from it
and from Part B.

All data are generated at G1, and the generator applies G1's 1/<cos theta>, so
the phi reference is 0.2081 for every arm (mac's correction at approval).

Run:  .venv/bin/python -m scripts.e1e_part_e {task0,round1,round2,round3}
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
import time

import numpy as np

from descatter.provenance import REPO_ROOT, Run

OUT = REPO_ROOT / "results" / "e1e_part_e"
PART_D = REPO_ROOT / "results" / "e1e_part_d"

N_M = 1.44
F_BETA_TRUE, PHI_TRUE = 0.1, 0.20
RADII = [3.0, 3.5, 4.0]
DELTAS = [-0.04, 0.06, 0.10]
PRIMARY_DELTA = 0.06
DELTA_CRIT = 45.8
SEED_BASE = 998000
N_WORKERS = 18
BUDGET_H = 7.0
SINE_PERIOD_CM1 = 50.0

#: name -> (NA, eps); eps None means Part C's axial cone
GEOMETRIES = {
    "G1": (0.50, 0.50),                      # nominal: all data, arm M's fit
    "eps_0.40": (0.50, 0.40), "eps_0.45": (0.50, 0.45),
    "eps_0.55": (0.50, 0.55), "eps_0.60": (0.50, 0.60),
    "NA_0.45": (0.45, 0.50), "NA_0.55": (0.55, 0.50),
    "G0": (0.62, 0.30),                      # Part D's geometry, arm P's fit
    "cone": (0.50, None),                    # axial reference for r(nu)
}
DATA_GEOMETRY = "G1"


def _precompute(name: str, n_mu: int = 801):
    """Part E's own geometry resolution. Never reads Part D's table."""
    from descatter import aperture as ap

    na, eps = GEOMETRIES[name]
    if eps is None:
        _, to = ap.annulus_angles(na, 0.0, N_M)
        pre = ap.AperturePrecompute(0.0, to, n_mu=n_mu, mu_lo=float(np.cos(to)),
                                    kernel=lambda psi: ap.kernel_cone(psi, to))
        pre.mean_cos = 1.0                   # axial illumination is one direction
        return pre
    ti, to = ap.annulus_angles(na, eps, N_M)
    return ap.AperturePrecompute(ti, to, n_mu=n_mu)


def _truth_nk(nu, delta: float):
    from descatter import physics as ph

    def kf(w):
        return ph.tissue_k(w, F_BETA_TRUE, 1.0)

    return ((N_M + delta) + ph.kk_dn_extended(nu, kf)).numpy(), kf(nu).numpy()


def q_coll_reference(nu, a_um, n, k, pre):
    """The GENERATOR's Q_coll: a direct i_unpolarized integral, as Part D."""
    import miepython

    from descatter import physics as ph

    x = 2.0 * np.pi * a_um * ph.UM_TO_CM * (N_M * np.asarray(nu, float))
    m = np.asarray(n, float) / N_M - 1j * np.asarray(k, float) / N_M
    return np.array([2 * np.pi * np.trapezoid(
        np.ravel(miepython.i_unpolarized(m[i], float(x[i]), pre.mu, norm="qsca"))
        * pre.K, pre.mu) for i in range(x.size)])


def phi_reference() -> float:
    """0.2081: PHI_TRUE / <cos theta> at G1, applied to ALL data."""
    return PHI_TRUE / _precompute(DATA_GEOMETRY).mean_cos


def generate(nu, a_um: float, delta: float, geometry: str | None = DATA_GEOMETRY):
    """Apparent absorbance. `geometry=None` is the no-aperture reference."""
    import torch

    from descatter import medium as md
    from descatter import physics as ph

    n, k = _truth_nk(nu, delta)
    nun = nu.numpy()
    qext = md.qext_mie_medium(nun, a_um, n, k, N_M)
    if geometry is None:
        q, phi_eff = qext, PHI_TRUE
    else:
        pre = _precompute(geometry)
        q = qext - q_coll_reference(nun, a_um, n, k, pre)
        phi_eff = PHI_TRUE / pre.mean_cos
    a_app, _ = ph.apparent_absorbance(torch.as_tensor(q, dtype=ph.DTYPE), phi_eff)
    return a_app.numpy()


# --------------------------------------------------------------------------
def _solve_case(job: dict) -> dict:
    """One case: Part D's procedure with Part E's geometries."""
    import torch
    from scipy.optimize import minimize

    torch.set_num_threads(1)
    from descatter import aperture as ap_mod
    from descatter import infer_e1 as inf
    from descatter import medium as md
    from descatter import physics as ph
    from descatter import refit as rf
    from scripts.e1e_part_b import (CHI2_90, LAMBDAS, N_STARTS, PARAMS, _on_bound,
                                    _window, local_minima, snr10)

    t0 = time.perf_counter()
    a_true, delta = job["a_um"], job["delta"]
    nu = ph.wavenumber_grid()
    sel = _window(nu).numpy()
    sigma = ph.sigma_for_radius(a_true)
    data = np.asarray(job["data"], dtype=float)
    fit_geom = job.get("fit_geometry")
    pre = _precompute(fit_geom) if fit_geom else None
    nun = nu.numpy()

    def problem(fixed):
        return inf.E1Problem(nu=nu, data=data, sigma=sigma, condition="raw",
                             fixed=fixed, gauge=False)

    def model_A(p, vec):
        th = ph.Theta(**p.full_theta(vec))

        def kf(w):
            return ph.tissue_k(w, th.f_beta, th.amplitude)

        k = kf(nu)
        n = th.n_inf + ph.kk_dn_extended(nu, kf)
        q = md.qext_mie_medium(nun, th.a_um, n.numpy(), k.numpy(), N_M)
        if pre is not None:
            x = 2.0 * np.pi * th.a_um * ph.UM_TO_CM * (N_M * nun)
            m = n.numpy() / N_M - 1j * k.numpy() / N_M
            q = q - ap_mod.q_coll_fast(m, x, pre)
        a_app, valid = ph.apparent_absorbance(
            torch.as_tensor(q, dtype=ph.DTYPE), th.phi,
            th.baseline_offset, th.baseline_slope, nu)
        return a_app.numpy(), bool(valid.all())

    def chi2_of(p, vec):
        y, ok = model_A(p, vec)
        if not ok:
            return 1e18
        r = (p.target - y)[sel]
        return float(r @ r / sigma**2)

    rng = np.random.default_rng(job["seed"])
    deadline = job.get("deadline")
    solved, warm, timed_out = {}, {}, False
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
        starts = [list(np.clip([d[n] for n in names], lo, hi)) for d in (
            {**base, "n_inf": N_M + delta / lam, "amplitude": 1.0 / lam},
            {**base, "n_inf": N_M - delta / lam, "amplitude": 1.0 / lam},
            {**base, "n_inf": N_M + delta, "amplitude": 1.0})]
        if warm:
            starts.append(list(warm[min(warm, key=lambda L: abs(L - lam))]))
        while len(starts) < N_STARTS:
            starts.append(list(np.clip(np.array(starts[0])
                                       + rng.normal(0, 0.15, lo.size) * (hi - lo),
                                       lo, hi)))
        best, bx, br = np.inf, None, None
        for s0 in starts:
            r = minimize(lambda v: chi2_of(p, v), np.clip(s0, lo, hi),
                         method="L-BFGS-B", bounds=bounds,
                         options={"maxiter": 2000, "maxfun": 20000, "eps": 1e-7})
            if r.fun < best:
                best, bx, br = float(r.fun), list(r.x), r
        warm[lam] = bx
        full = p.full_theta(bx)
        vals = {k: float(full[k]) for k in PARAMS}
        solved[lam] = {"chi2": best, "params": vals,
                       "on_bound": _on_bound(vals, p.bounds),
                       "exit_status": int(br.status), "nfev": int(br.nfev), "x": bx}

    lams = sorted(solved)
    curve = [solved[L]["chi2"] for L in lams]
    refits = []
    if curve:
        pf = problem({})
        fn = pf.free_names
        fb = [pf.bounds[n] for n in fn]

        def residual(vec):
            y, ok = model_A(pf, vec)
            if not ok:
                return np.full(int(sel.sum()), 1e6)
            return ((pf.target - y)[sel]) / sigma

        for i in local_minima(curve):
            if deadline and time.perf_counter() > deadline:
                timed_out = True
                break
            L = lams[i]
            d = dict(solved[L]["params"])
            d["a_um"] = L * a_true
            r = rf.refit_free_a(residual, [d[n] for n in fn], fb)
            full = pf.full_theta(list(r.x))
            vals = {k: float(full[k]) for k in PARAMS}
            res = residual(r.x)
            refits.append({"from_lambda": L, "chi2": r.chi2, "params": vals,
                           "on_bound": _on_bound(vals, pf.bounds),
                           "a_fit_um": vals["a_um"],
                           "bias": vals["a_um"] / a_true - 1.0,
                           "exit_status": r["status"], "nfev": r["nfev"],
                           "max_abs_residual_sigma": float(np.max(np.abs(res)))})

    out = {k: job[k] for k in ("kind", "arm", "label", "seed", "a_um", "delta")}
    out["fit_geometry"] = fit_geom
    out["lambdas"] = lams
    out["chi2"] = curve
    out["solved"] = {str(L): {k: v for k, v in solved[L].items() if k != "x"}
                     for L in lams}
    out["refits"] = refits
    out["timed_out"] = timed_out
    out["wall_s"] = round(time.perf_counter() - t0, 1)
    if not refits:
        out["class"] = "CAPPED" if timed_out else "INCOMPLETE"
        return out
    best = min(refits, key=lambda r: r["chi2"])
    floor = min(min(curve), best["chi2"])
    dchi2 = [c - floor for c in curve]
    inside = [L for L, dd in zip(lams, dchi2) if dd <= CHI2_90]
    b = best["bias"]
    out.update({
        "dchi2": dchi2, "misfit_delta": floor,
        "delta_ge_crit": bool(floor >= DELTA_CRIT),
        "interval_lambda": [min(inside), max(inside)] if inside else None,
        "SNR10": snr10(lams, dchi2), "n_local_minima": len(refits),
        "best_refit": best, "bias": b,
        "n_inf_fit": best["params"]["n_inf"],
        "f_beta_error": best["params"]["f_beta"] - F_BETA_TRUE,
        "phi_fit": best["params"]["phi"],
        "phi_reference": phi_reference(),
        "phi_error_vs_reference": best["params"]["phi"] - phi_reference(),
        "amplitude_fit": best["params"]["amplitude"],
        "active_bounds": best["on_bound"],
        "max_abs_residual_sigma": best["max_abs_residual_sigma"],
        "margin_bias_points": 10.0 - abs(100 * b),
        "margin_delta": floor - DELTA_CRIT,
        "delta_over_b2": floor / b**2 if b else float("inf"),
        "delta_over_b2_threshold": DELTA_CRIT / 0.1**2,
        "class": ("ROBUST" if abs(b) <= 0.10 else
                  "FLAGGED" if floor >= DELTA_CRIT else "SILENT"),
    })
    return out


# --------------------------------------------------------------------------
def _jobs_round1(nu):
    """U (9) at three contrasts, M (3), and the six positive controls."""
    from descatter import physics as ph

    jobs, i = [], 0
    for d in DELTAS:
        for a in RADII:
            jobs.append({"kind": "case", "arm": "U", "delta": d, "a_um": a,
                         "label": f"UD{d:+.2f}a{a}", "seed": SEED_BASE + i,
                         "fit_geometry": None,
                         "data": generate(nu, a, d).tolist()})
            i += 1
    for a in RADII:
        jobs.append({"kind": "case", "arm": "M", "delta": PRIMARY_DELTA, "a_um": a,
                     "label": f"M_G1_a{a}", "seed": SEED_BASE + i,
                     "fit_geometry": "G1",
                     "data": generate(nu, a, PRIMARY_DELTA).tolist()})
        i += 1
    for a in RADII:
        jobs.append({"kind": "pos_bias", "arm": "ctrl", "delta": PRIMARY_DELTA,
                     "a_um": a, "label": f"posb_a{a}", "seed": SEED_BASE + 900 + i,
                     "fit_geometry": "G1",
                     "data": generate(nu, 1.07 * a, PRIMARY_DELTA).tolist()})
        i += 1
    for a in RADII:
        sigma = ph.sigma_for_radius(a)
        base = generate(nu, a, PRIMARY_DELTA)
        sine = sigma * np.sin(2 * np.pi * nu.numpy() / SINE_PERIOD_CM1)
        jobs.append({"kind": "pos_misfit", "arm": "ctrl", "delta": PRIMARY_DELTA,
                     "a_um": a, "label": f"posm_a{a}", "seed": SEED_BASE + 950 + i,
                     "fit_geometry": "G1", "data": (base + sine).tolist()})
        i += 1
    return jobs


def _jobs_round2(nu):
    """E-eps at four offsets (12) and arm P, Part D's G0 as the fit (3)."""
    jobs, i = [], 200
    for g in ("eps_0.40", "eps_0.45", "eps_0.55", "eps_0.60"):
        for a in RADII:
            jobs.append({"kind": "case", "arm": f"E-eps:{g}", "delta": PRIMARY_DELTA,
                         "a_um": a, "label": f"{g}_a{a}", "seed": SEED_BASE + i,
                         "fit_geometry": g,
                         "data": generate(nu, a, PRIMARY_DELTA).tolist()})
            i += 1
    for a in RADII:
        jobs.append({"kind": "case", "arm": "P:G0", "delta": PRIMARY_DELTA,
                     "a_um": a, "label": f"P_G0_a{a}", "seed": SEED_BASE + i,
                     "fit_geometry": "G0",
                     "data": generate(nu, a, PRIMARY_DELTA).tolist()})
        i += 1
    return jobs


def _jobs_round3(nu):
    jobs, i = [], 300
    for g in ("NA_0.45", "NA_0.55"):
        for a in RADII:
            jobs.append({"kind": "case", "arm": f"E-NA:{g}", "delta": PRIMARY_DELTA,
                         "a_um": a, "label": f"{g}_a{a}", "seed": SEED_BASE + i,
                         "fit_geometry": g,
                         "data": generate(nu, a, PRIMARY_DELTA).tolist()})
            i += 1
    return jobs


def _spent_h():
    out = {}
    for k in ("task0", "round1", "round2", "round3"):
        f = OUT / k / "run.json"
        if not f.exists():
            out[k] = 0.0
            continue
        d = json.loads(f.read_text())
        out[k] = d["notes"].get("wall_h") or d["wall_time_s"] / 3600.0
    out["total_h"] = sum(out.values())
    out["remaining_h"] = BUDGET_H - out["total_h"]
    return out


def _run(jobs, run_id, cap_h, extra=None):
    stream = OUT / f"{run_id}_cases.jsonl"
    t0 = time.perf_counter()
    jobs = [{**j, "deadline": t0 + cap_h * 3600} for j in jobs]
    res = []
    with Run("e1e_part_e", run_id, config={
            "n_m": N_M, "geometries": {k: list(v) for k, v in GEOMETRIES.items()},
            "data_geometry": DATA_GEOMETRY, "phi_reference": phi_reference(),
            "delta_crit": DELTA_CRIT, "seed_base": SEED_BASE, "cap_h": cap_h,
            "workers": N_WORKERS,
            "jobs": [{k: v for k, v in j.items() if k not in ("deadline", "data")}
                     for j in jobs], **(extra or {})}) as run:
        # every write happens after the Run is open (36c4319)
        if extra and extra.get("write_after_open"):
            (OUT / extra["write_after_open"]).write_text(
                json.dumps(extra["projection"], indent=2) + "\n")
        ctx = mp.get_context("spawn")
        with ctx.Pool(min(N_WORKERS, len(jobs))) as pool:
            for r in pool.imap_unordered(_solve_case, jobs):
                res.append(r)
                with open(stream, "a") as fh:
                    fh.write(json.dumps(r) + "\n")
                print(f"  {len(res)}/{len(jobs)}  {r['label']:>14} "
                      f"{r.get('class','?'):>9} b={100*r.get('bias', float('nan')):+7.2f}% "
                      f"d={r.get('misfit_delta', float('nan')):9.3e} "
                      f"{r['wall_s']:6.1f}s{'  CAPPED' if r['timed_out'] else ''}",
                      flush=True)
        wall = time.perf_counter() - t0
        run.notes["wall_h"] = round(wall / 3600, 4)
        run.notes["cases"] = len(res)
    return res, wall


def task0() -> None:
    import torch

    from descatter import aperture as ap
    from descatter import medium as md
    from descatter import physics as ph

    for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[v] = "1"
    torch.set_num_threads(1)
    nu = ph.wavenumber_grid()
    nun = nu.numpy()
    t0 = time.perf_counter()
    with Run("e1e_part_e", "task0", config={
            "purpose": "Part E task 0: geometry table, descriptive outputs, f, gate",
            "geometries": {k: list(v) for k, v in GEOMETRIES.items()},
            "phi_reference": phi_reference(), "budget_h": BUDGET_H}) as run:
        OUT.mkdir(parents=True, exist_ok=True)
        pres = {g: _precompute(g) for g in GEOMETRIES}
        rep = {"geometry": {}, "r_nu": {}, "effect_sigma": {},
               "phi_reference": phi_reference()}
        for g, pre in pres.items():
            na, eps = GEOMETRIES[g]
            rep["geometry"][g] = {
                "NA": na, "eps": eps,
                "theta_in_deg": float(np.degrees(pre.th_in)),
                "theta_out_deg": float(np.degrees(pre.th_out)),
                "mean_cos_theta": pre.mean_cos,
                "one_over_mean_cos": 1.0 / pre.mean_cos,
                "ring_solid_angle_over_2pi": float(np.cos(pre.th_in)
                                                   - np.cos(pre.th_out)),
                "K_at_zero": float(pre.K[-1])}
        n, k = _truth_nk(nu, PRIMARY_DELTA)
        for a in RADII:
            sigma = ph.sigma_for_radius(a)
            qext = md.qext_mie_medium(nun, a, n, k, N_M)
            base, _ = ph.apparent_absorbance(
                torch.as_tensor(qext, dtype=ph.DTYPE), PHI_TRUE)
            base = base.numpy()
            qc = {g: q_coll_reference(nun, a, n, k, pres[g]) for g in GEOMETRIES}
            for g in GEOMETRIES:
                # phi MATCHED on both sides (Part D's corrected definition)
                app, _ = ph.apparent_absorbance(
                    torch.as_tensor(qext - qc[g], dtype=ph.DTYPE), PHI_TRUE)
                rep["effect_sigma"].setdefault(g, {})[f"a{a}"] = float(
                    np.max(np.abs(app.numpy() - base)) / sigma)
                for ref in ("G0", "cone"):
                    r = qc[g] / qc[ref]
                    rep["r_nu"].setdefault(f"{g}_over_{ref}", {})[f"a{a}"] = {
                        "min": float(np.min(r)), "median": float(np.median(r)),
                        "max": float(np.max(r))}
        # f at G1
        pre = pres["G1"]
        x = 2.0 * np.pi * 3.5 * ph.UM_TO_CM * (N_M * nun)
        m = n / N_M - 1j * k / N_M
        reps = 5
        t = time.perf_counter()
        for _ in range(reps):
            md.qext_mie_medium(nun, 3.5, n, k, N_M)
        t_plain = (time.perf_counter() - t) / reps
        t = time.perf_counter()
        for _ in range(reps):
            md.qext_mie_medium(nun, 3.5, n, k, N_M)
            ap.q_coll_fast(m, x, pre)
        t_ap = (time.perf_counter() - t) / reps
        f = t_ap / t_plain
        rep["timing"] = {"plain_mie_ms": 1000 * t_plain,
                         "with_aperture_ms": 1000 * t_ap, "f": f}
        (OUT / "task0.json").write_text(json.dumps(rep, indent=2) + "\n")
        _figure(pres, rep)
        run.notes["f"] = f
        run.notes["wall_h"] = round((time.perf_counter() - t0) / 3600, 4)

    print(f"{'geom':>9} {'th_in-th_out':>14} {'ring/2pi':>9} {'1/<cos>':>8} "
          f"{'r vs G0 (a3.5)':>17} {'effect/sigma 3/3.5/4':>24}")
    for g in GEOMETRIES:
        gg = rep["geometry"][g]
        rr = rep["r_nu"][f"{g}_over_G0"]["a3.5"]
        es = [rep["effect_sigma"][g][f"a{a}"] for a in RADII]
        print(f"{g:>9} {gg['theta_in_deg']:6.2f}-{gg['theta_out_deg']:5.2f} "
              f"{gg['ring_solid_angle_over_2pi']:9.4f} {gg['one_over_mean_cos']:8.4f} "
              f"{rr['min']:7.3f}-{rr['max']:7.3f}  {es[0]:7.1f} {es[1]:7.1f} {es[2]:7.1f}")
    print(f"\nphi reference (G1): {phi_reference():.6f}")
    print(f"f = {f:.2f}  (plain {1000*t_plain:.1f} ms, with aperture {1000*t_ap:.1f} ms)")
    per_case = 0.9 * f
    proj12 = (time.perf_counter() - t0) / 3600 + 2 * per_case
    proj123 = proj12 + per_case
    print(f"projection: task0 + rounds 1-2 = {proj12:.2f} h, "
          f"+ round 3 = {proj123:.2f} h, cap {BUDGET_H} h")
    if proj12 > BUDGET_H:
        raise SystemExit(f"rounds 1-2 project {proj12:.2f} h over the {BUDGET_H} h "
                         "cap; stopping and reporting (request 14, task 2)")
    print("  rounds 1-2 fit; round 3 gated after round 2")


def _figure(pres, rep) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(1, 2, figsize=(12.5, 4.4), constrained_layout=True)
    for g in ("G1", "G0", "cone"):
        pre = pres[g]
        ax[0].plot(np.degrees(np.arccos(np.clip(pre.mu, -1, 1))), pre.K, lw=1.3,
                   label=f"{g} ({GEOMETRIES[g][0]}, {GEOMETRIES[g][1]})")
    for g in ("eps_0.40", "eps_0.60", "NA_0.45", "NA_0.55"):
        pre = pres[g]
        ax[0].plot(np.degrees(np.arccos(np.clip(pre.mu, -1, 1))), pre.K, lw=0.8,
                   ls="--", label=g)
    ax[0].set_xlabel("ψ, degrees from the incident direction")
    ax[0].set_ylabel("K(ψ)")
    ax[0].set_title("collection kernel: G1 against G0 and the offsets", fontsize=10)
    ax[0].legend(fontsize=7, frameon=False)
    for g in GEOMETRIES:
        if g in ("G0", "cone"):
            continue
        v = [rep["effect_sigma"][g][f"a{a}"] for a in RADII]
        ax[1].plot(RADII, v, marker="o", lw=1.1, label=g)
    ax[1].plot(RADII, [rep["effect_sigma"]["G0"][f"a{a}"] for a in RADII],
               marker="s", lw=1.6, color="k", label="G0 (Part D)")
    ax[1].set_xlabel("a$_{true}$ / µm")
    ax[1].set_ylabel("max |ΔA$_{app}$| / σ   (φ matched)")
    ax[1].set_title("aperture effect size", fontsize=10)
    ax[1].legend(fontsize=7, frameon=False)
    fig.suptitle("E1e Part E task 0: the likely PCUK2023 geometry, n_m = 1.44",
                 fontsize=10)
    fig.savefig(OUT / "task0_kernel.png", dpi=110)
    plt.close(fig)


def main() -> None:
    for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[v] = "1"
    ap_ = argparse.ArgumentParser()
    ap_.add_argument("mode", choices=["task0", "round1", "round2", "round3"])
    args = ap_.parse_args()
    if args.mode == "task0":
        task0()
    else:
        from scripts._e1e_e_rounds import run_round
        run_round(args.mode)


if __name__ == "__main__":
    main()
