"""E1e Part D: does a fit that includes the aperture recover the radius?

docs/EXPERIMENTS.md -> E1e -> Part D. Request:
comms/2026-12-09_mac_to_watford_12.md.

Task 0 here: the data generator, the descriptive outputs, the timing and the
cost gate. The generator integrates `i_unpolarized` directly, as Part C did;
the fit uses `descatter.aperture.q_coll_fast`. They are separate
implementations so a mismatch shows up (test 6), and the generator is never
called inside a fit.

Run:  .venv/bin/python -m scripts.e1e_part_d task0
"""

from __future__ import annotations

import argparse
import json
import os
import time

import numpy as np

from descatter.provenance import REPO_ROOT, Run

OUT = REPO_ROOT / "results" / "e1e_part_d"

N_M = 1.44
F_BETA_TRUE, PHI_TRUE = 0.1, 0.20
RADII = [3.0, 3.5, 4.0]
DELTAS = [-0.04, 0.06, 0.10]
PRIMARY_DELTA = 0.06
#: name -> (NA, eps); eps None means Part C's axial cone
GEOMETRIES = {
    "cone": (0.62, None), "filled": (0.62, 0.0), "G0": (0.62, 0.30),
    "eps_lo": (0.62, 0.15), "eps_hi": (0.62, 0.45),
    "NA_lo": (0.57, 0.30), "NA_hi": (0.67, 0.30),
}
F_GATE = 2.5
BUDGET_H = 5.0


def _precompute(name: str, n_mu: int = 801):
    from descatter import aperture as ap

    na, eps = GEOMETRIES[name]
    if eps is None:                      # Part C's cone: a hard step at th_out
        _, to = ap.annulus_angles(na, 0.0, N_M)
        pre = ap.AperturePrecompute(0.0, to, n_mu=n_mu, mu_lo=float(np.cos(to)),
                                    kernel=lambda psi: ap.kernel_cone(psi, to))
        # axial illumination is a SINGLE direction on the axis, so <cos theta>
        # is 1. AperturePrecompute averages over a filled cone and returns
        # 1.051, which would put a spurious phi rescaling on Part C's geometry
        # (mac, amendment 2).
        pre.mean_cos = 1.0
        return pre
    ti, to = ap.annulus_angles(na, eps, N_M)
    return ap.AperturePrecompute(ti, to, n_mu=n_mu)


def _truth_nk(nu, delta: float):
    from descatter import physics as ph

    def kf(w):
        return ph.tissue_k(w, F_BETA_TRUE, 1.0)

    return ((N_M + delta) + ph.kk_dn_extended(nu, kf)).numpy(), kf(nu).numpy()


def q_coll_reference(nu, a_um, n, k, pre) -> np.ndarray:
    """The GENERATOR's Q_coll: a direct i_unpolarized integral, as Part C did.

    Deliberately a separate implementation from `aperture.q_coll_fast`.
    """
    import miepython

    from descatter import physics as ph

    x = 2.0 * np.pi * a_um * ph.UM_TO_CM * (N_M * np.asarray(nu, float))
    m = np.asarray(n, float) / N_M - 1j * np.asarray(k, float) / N_M
    return np.array([2 * np.pi * np.trapezoid(
        np.ravel(miepython.i_unpolarized(m[i], float(x[i]), pre.mu, norm="qsca"))
        * pre.K, pre.mu) for i in range(x.size)])


def generate(nu, a_um: float, delta: float, geometry: str | None):
    """Apparent absorbance. `geometry=None` is the no-aperture reference.

    The 1/<cos theta> factor is included here and NOT in the fit models, so a
    fit recovers phi about 5.6 % high at G0 by construction (reply 21).
    """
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

    with Run("e1e_part_d", "task0", config={
            "purpose": "Part D task 0: kernel, descriptive outputs, timing and "
                       "the cost gate",
            "geometries": {k: list(v) if v[1] is not None else [v[0], "axial cone"]
                           for k, v in GEOMETRIES.items()},
            "n_m": N_M, "radii": RADII, "deltas": DELTAS,
            "primary_delta": PRIMARY_DELTA, "f_gate": F_GATE,
            "budget_h": BUDGET_H,
            "generator": "direct i_unpolarized integral, separate from the fit's "
                         "aperture.q_coll_fast",
            "phi_factor": "1/<cos theta> is in the generator, not the fit"}) as run:
        OUT.mkdir(parents=True, exist_ok=True)
        pres = {g: _precompute(g) for g in GEOMETRIES}
        rep = {"geometry": {}, "effect_sigma": {}, "r_nu": {}}

        for g, pre in pres.items():
            na, eps = GEOMETRIES[g]
            rep["geometry"][g] = {
                "NA": na, "eps": eps,
                "theta_in_deg": float(np.degrees(pre.th_in)),
                "theta_out_deg": float(np.degrees(pre.th_out)),
                "mean_cos_theta": pre.mean_cos,
                "phi_factor_1_over_mean_cos": 1.0 / pre.mean_cos,
                "K_at_zero": float(pre.K[-1]),
            }

        # r(nu) = Q_coll(geometry) / Q_coll(cone), and the effect's size in sigma
        n, k = _truth_nk(nu, PRIMARY_DELTA)
        for a in RADII:
            sigma = ph.sigma_for_radius(a)
            base = generate(nu, a, PRIMARY_DELTA, None)
            qc_cone = q_coll_reference(nun, a, n, k, pres["cone"])
            for g in GEOMETRIES:
                qc = q_coll_reference(nun, a, n, k, pres[g])
                r = qc / qc_cone
                app = generate(nu, a, PRIMARY_DELTA, g)
                rep["r_nu"].setdefault(g, {})[f"a{a}"] = {
                    "min": float(np.min(r)), "median": float(np.median(r)),
                    "max": float(np.max(r))}
                rep["effect_sigma"].setdefault(g, {})[f"a{a}"] = float(
                    np.max(np.abs(app - base)) / sigma)

        # the cost ratio f: one forward evaluation, fast aperture vs plain Mie
        pre = pres["G0"]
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
        proj = 0.5 + 1.8 * f
        rep["timing"] = {
            "plain_mie_ms": 1000 * t_plain, "with_aperture_ms": 1000 * t_ap,
            "f": f, "projected_total_h": proj, "budget_h": BUDGET_H,
            "f_gate": F_GATE, "within_gate": bool(f <= F_GATE),
            "note": "an_bn for all 441 wavenumbers is included in the aperture "
                    "timing; it costs about 24 ms, less than a plain Q_ext call"}
        (OUT / "task0.json").write_text(json.dumps(rep, indent=2) + "\n")
        _figure(nu, pres, rep)
        run.notes["f"] = f
        run.notes["projected_total_h"] = proj
        run.notes["within_gate"] = bool(f <= F_GATE)

    print(f"{'geometry':>8} {'th_in-th_out':>14} {'1/<cos>':>8} "
          f"{'r(nu) min-max':>18} {'effect / sigma, a=3/3.5/4':>28}")
    for g in GEOMETRIES:
        gg = rep["geometry"][g]
        rr = rep["r_nu"][g]["a3.5"]
        es = [rep["effect_sigma"][g][f"a{a}"] for a in RADII]
        print(f"{g:>8} {gg['theta_in_deg']:6.1f}-{gg['theta_out_deg']:5.1f} "
              f"{gg['phi_factor_1_over_mean_cos']:8.4f} "
              f"{rr['min']:8.3f}-{rr['max']:7.3f}  "
              f"{es[0]:8.1f} {es[1]:8.1f} {es[2]:8.1f}")
    t = rep["timing"]
    print(f"\nf = {t['f']:.2f}  (plain {t['plain_mie_ms']:.1f} ms, with aperture "
          f"{t['with_aperture_ms']:.1f} ms)")
    print(f"projected total {t['projected_total_h']:.2f} h against {BUDGET_H} h; "
          f"gate f <= {F_GATE}: {'PASS' if t['within_gate'] else 'FAIL'}")
    if not t["within_gate"]:
        raise SystemExit(f"f = {t['f']:.2f} over the gate; stopping, trimming "
                         "nothing (request 12, task 0)")


def effect_corrected() -> None:
    """Re-measure the aperture effect with phi MATCHED on both sides.

    task0.json's effect_sigma compared A_app at phi/<cos theta> against a
    reference at plain phi, so every number carried a rescaling of phi that a
    fit absorbs exactly, and the axial cone wrongly got a factor of 1.051
    (mac, amendment 2). Descriptive only; task0.json is left as it was.
    """
    import torch

    from descatter import medium as md
    from descatter import physics as ph

    for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[v] = "1"
    torch.set_num_threads(1)
    nu = ph.wavenumber_grid()
    nun = nu.numpy()
    old = json.loads((OUT / "task0.json").read_text())

    with Run("e1e_part_d", "effect_corrected", config={
            "purpose": "re-measure the aperture effect with phi matched on both "
                       "sides and the axial cone at <cos theta> = 1 "
                       "(request 12, amendment 2)",
            "corrects": "results/e1e_part_d/task0.json -> effect_sigma",
            "phi_used": "PHI_TRUE on BOTH sides, so the comparison isolates the "
                        "aperture's effect on Q rather than a phi rescaling"}) as run:
        n, k = _truth_nk(nu, PRIMARY_DELTA)
        rep = {"phi_matched_effect_sigma": {}, "original_effect_sigma":
               old["effect_sigma"], "note": effect_corrected.__doc__}
        for a in RADII:
            sigma = ph.sigma_for_radius(a)
            qext = md.qext_mie_medium(nun, a, n, k, N_M)
            base, _ = ph.apparent_absorbance(
                torch.as_tensor(qext, dtype=ph.DTYPE), PHI_TRUE)
            base = base.numpy()
            for g in GEOMETRIES:
                pre = _precompute(g)
                q = qext - q_coll_reference(nun, a, n, k, pre)
                app, _ = ph.apparent_absorbance(
                    torch.as_tensor(q, dtype=ph.DTYPE), PHI_TRUE)
                rep["phi_matched_effect_sigma"].setdefault(g, {})[f"a{a}"] = float(
                    np.max(np.abs(app.numpy() - base)) / sigma)
        (OUT / "task0_effect_corrected.json").write_text(
            json.dumps(rep, indent=2) + "\n")
        run.notes["G0_over_cone"] = {
            f"a{a}": rep["phi_matched_effect_sigma"]["G0"][f"a{a}"]
                     / rep["phi_matched_effect_sigma"]["cone"][f"a{a}"]
            for a in RADII}

    print(f"{'geometry':>8}  {'phi-matched effect / sigma':>28}   "
          f"{'as first reported':>22}")
    for g in GEOMETRIES:
        new = [rep["phi_matched_effect_sigma"][g][f"a{a}"] for a in RADII]
        o = [old["effect_sigma"][g][f"a{a}"] for a in RADII]
        print(f"{g:>8}  {new[0]:8.1f} {new[1]:8.1f} {new[2]:8.1f}   "
              f"{o[0]:7.1f} {o[1]:7.1f} {o[2]:7.1f}")
    print("\nG0 as a fraction of the cone, phi matched:")
    for a in RADII:
        r = (rep["phi_matched_effect_sigma"]["G0"][f"a{a}"]
             / rep["phi_matched_effect_sigma"]["cone"][f"a{a}"])
        print(f"  a = {a}: {r:.3f}")


def _figure(nu, pres, rep) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    n, k = _truth_nk(nu, PRIMARY_DELTA)
    nun = nu.numpy()
    fig, ax = plt.subplots(1, 2, figsize=(12.5, 4.4), constrained_layout=True)
    for g, pre in pres.items():
        psi = np.degrees(np.arccos(np.clip(pre.mu, -1, 1)))
        ax[0].plot(psi, pre.K, lw=1.2, label=g)
    ax[0].set_xlabel("ψ, degrees from the incident direction")
    ax[0].set_ylabel("K(ψ)")
    ax[0].set_title("collection kernel", fontsize=10)
    ax[0].legend(fontsize=7, frameon=False)
    qc_cone = q_coll_reference(nun, 3.5, n, k, pres["cone"])
    for g in pres:
        if g == "cone":
            continue
        ax[1].plot(nun, q_coll_reference(nun, 3.5, n, k, pres[g]) / qc_cone,
                   lw=1.1, label=g)
    ax[1].axhline(1.0, color="k", lw=0.8)
    ax[1].set_xlabel("wavenumber / cm$^{-1}$")
    ax[1].set_ylabel("$r(\\nu) = Q_{coll}$ / $Q_{coll}$(cone)")
    ax[1].set_title("collected scatter against Part C's cone, a = 3.5 µm",
                    fontsize=10)
    ax[1].invert_xaxis()
    ax[1].legend(fontsize=7, frameon=False)
    fig.suptitle("E1e Part D task 0: the Cassegrain-like aperture, n_m = 1.44",
                 fontsize=10)
    fig.savefig(OUT / "task0_kernel.png", dpi=110)
    plt.close(fig)


def main() -> None:
    ap_ = argparse.ArgumentParser()
    ap_.add_argument("mode", choices=["task0", "effect", "round1", "round2"])
    args = ap_.parse_args()
    if args.mode == "effect":
        effect_corrected()
    elif args.mode == "round1":
        round1()
    elif args.mode == "round2":
        round2()
    else:
        task0()



# --------------------------------------------------------------------------
# rounds 1 and 2: Part C's procedure, with the aperture optionally in the fit
# --------------------------------------------------------------------------
SEED_BASE = 997000
DELTA_CRIT = 45.8
SINE_PERIOD_CM1 = 50.0
N_WORKERS = 18


def _solve_case(job: dict) -> dict:
    """One case. `fit_geometry=None` is Part C's model, i.e. the aperture
    present in the data and ignored by the fit (arm U)."""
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


def _round1_jobs(nu):
    """Arm U (9) plus the six controls, all generated at G0."""
    from descatter import physics as ph

    jobs, i = [], 0
    for d in DELTAS:                      # arm U: aperture in the data, not the fit
        for a in RADII:
            jobs.append({"kind": "case", "arm": "U", "delta": d, "a_um": a,
                         "label": f"UD{d:+.2f}a{a}", "seed": SEED_BASE + i,
                         "fit_geometry": None,
                         "data": generate(nu, a, d, "G0").tolist()})
            i += 1
    for a in RADII:                       # positive, bias: +7 %, matched fit
        jobs.append({"kind": "pos_bias", "arm": "ctrl", "delta": PRIMARY_DELTA,
                     "a_um": a, "label": f"posb_a{a}", "seed": SEED_BASE + 900 + i,
                     "fit_geometry": "G0",
                     "data": generate(nu, 1.07 * a, PRIMARY_DELTA, "G0").tolist()})
        i += 1
    for a in RADII:                       # positive, misfit: 1 sigma sinusoid
        sigma = ph.sigma_for_radius(a)
        base = generate(nu, a, PRIMARY_DELTA, "G0")
        sine = sigma * np.sin(2 * np.pi * nu.numpy() / SINE_PERIOD_CM1)
        jobs.append({"kind": "pos_misfit", "arm": "ctrl", "delta": PRIMARY_DELTA,
                     "a_um": a, "label": f"posm_a{a}", "seed": SEED_BASE + 950 + i,
                     "fit_geometry": "G0", "data": (base + sine).tolist()})
        i += 1
    return jobs


def _round2_jobs(nu):
    """Arms K, M and E: the aperture in the fit, at the primary contrast."""
    jobs, i = [], 100
    spec = ([("K", "cone")] + [("M", "G0")]
            + [("E-NA", g) for g in ("NA_lo", "NA_hi")]
            + [("E-eps", g) for g in ("eps_lo", "eps_hi")])
    for arm, g in spec:
        for a in RADII:
            jobs.append({"kind": "case", "arm": f"{arm}:{g}", "delta": PRIMARY_DELTA,
                         "a_um": a, "label": f"{arm}_{g}_a{a}",
                         "seed": SEED_BASE + i, "fit_geometry": g,
                         "data": generate(nu, a, PRIMARY_DELTA, "G0").tolist()})
            i += 1
    return jobs


def _spent_h():
    out = {}
    for k in ("task0", "round1", "round2"):
        f = OUT / k / "run.json"
        if not f.exists():
            out[k] = 0.0
            continue
        d = json.loads(f.read_text())
        # task0 never put wall_h in its notes, so fall back to the wall_time_s
        # that Run always records. Charging it 0 understated the spend.
        out[k] = d["notes"].get("wall_h") or d["wall_time_s"] / 3600.0
    out["total_h"] = sum(out.values())
    out["remaining_h"] = BUDGET_H - out["total_h"]
    return out


def _run(jobs, run_id, cap_h, extra=None):
    import multiprocessing as mp

    stream = OUT / f"{run_id}_cases.jsonl"
    t0 = time.perf_counter()
    jobs = [{**j, "deadline": t0 + cap_h * 3600} for j in jobs]
    res = []
    with Run("e1e_part_d", run_id, config={
            "n_m": N_M, "geometries": {k: list(v) if v[1] is not None
                                       else [v[0], "axial cone"]
                                       for k, v in GEOMETRIES.items()},
            "delta_crit": DELTA_CRIT, "seed_base": SEED_BASE, "cap_h": cap_h,
            "workers": N_WORKERS,
            "jobs": [{k: v for k, v in j.items() if k not in ("deadline", "data")}
                     for j in jobs], **(extra or {})}) as run:
        # anything this stage wants on disk is written AFTER the Run opens
        if extra and extra.get("write_after_open"):
            (OUT / extra["write_after_open"]).write_text(
                json.dumps(extra["projection"], indent=2) + "\n")
        ctx = mp.get_context("spawn")
        with ctx.Pool(min(N_WORKERS, len(jobs))) as pool:
            for r in pool.imap_unordered(_solve_case, jobs):
                res.append(r)
                with open(stream, "a") as fh:
                    fh.write(json.dumps(r) + "\n")
                print(f"  {len(res)}/{len(jobs)}  {r['label']:>16} {r.get('class','?'):>9} "
                      f"b={100*r.get('bias', float('nan')):+7.2f}% "
                      f"d={r.get('misfit_delta', float('nan')):9.3e} "
                      f"{r['wall_s']:6.1f}s{'  CAPPED' if r['timed_out'] else ''}",
                      flush=True)
        wall = time.perf_counter() - t0
        run.notes["wall_h"] = round(wall / 3600, 4)
        run.notes["cases"] = len(res)
    return res, wall


def round1() -> None:
    from descatter import physics as ph

    for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[v] = "1"
    nu = ph.wavenumber_grid()
    sp = _spent_h()
    print(f"spent {sp['total_h']:.3f} h, round 1 gets {sp['remaining_h']:.3f} h")
    res, wall = _run(_round1_jobs(nu), "round1", sp["remaining_h"],
                     {"stage": "arm U plus the controls"})

    pb = [r for r in res if r["kind"] == "pos_bias"]
    pm = [r for r in res if r["kind"] == "pos_misfit"]
    pb_ok = all(abs(100 * r.get("bias", 9) - 7.0) <= 0.1
                and r.get("misfit_delta", 9) <= 1e-3 for r in pb)
    pm_ok = all(r.get("delta_ge_crit") for r in pm)
    rep = {"ALL_PASS": bool(pb_ok and pm_ok),
           "positive_bias": {
               "requires": "b = +7.0 +/- 0.1 % and chi2 <= 0.001, three radii",
               "exercises": "the fixed refit through the aperture-aware model",
               "would_catch": "a fit that cannot move the radius once the "
                              "aperture is in it",
               "passes": bool(pb_ok),
               "rows": [{"a_um": r["a_um"], "bias_pct": 100 * r.get("bias", float("nan")),
                         "chi2": r.get("misfit_delta")} for r in sorted(pb, key=lambda r: r["a_um"])]},
           "positive_misfit": {
               "requires": f"delta >= {DELTA_CRIT}, three radii",
               "exercises": "delta in the new fit model",
               "would_catch": "a delta measured from the wrong floor, or a fit "
                              "that absorbs structure it should not",
               "passes": bool(pm_ok),
               "rows": [{"a_um": r["a_um"], "delta": r.get("misfit_delta"),
                         "ge_crit": r.get("delta_ge_crit"),
                         "bias_pct": 100 * r.get("bias", float("nan"))}
                        for r in sorted(pm, key=lambda r: r["a_um"])]},
           "wall_h": round(wall / 3600, 4)}
    (OUT / "controls.json").write_text(json.dumps(rep, indent=2) + "\n")
    print(f"\ncontrols: bias {'PASS' if pb_ok else 'FAIL'}, "
          f"misfit {'PASS' if pm_ok else 'FAIL'}")
    for r in rep["positive_bias"]["rows"]:
        print(f"  pos_bias a={r['a_um']}: b {r['bias_pct']:+.3f} % chi2 {r['chi2']:.2e}")
    for r in rep["positive_misfit"]["rows"]:
        print(f"  pos_misfit a={r['a_um']}: delta {r['delta']:.4g} >= {DELTA_CRIT}? "
              f"{r['ge_crit']}")
    print("\narm U:")
    for r in sorted([x for x in res if x["arm"] == "U"],
                    key=lambda r: (r["delta"], r["a_um"])):
        print(f"  D{r['delta']:+.2f} a{r['a_um']}: {r['class']:>8} "
              f"b {100*r['bias']:+7.2f} %  delta {r['misfit_delta']:9.3e}  "
              f"d/b2 {r['delta_over_b2']:9.0f}")
    if not rep["ALL_PASS"]:
        raise SystemExit("a control FAILED; stopping before round 2 (request 12)")

def round2() -> None:
    """Arms K, M and E, after the re-projection gate."""
    from descatter import physics as ph

    for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[v] = "1"
    nu = ph.wavenumber_grid()
    sp = _spent_h()
    r1 = [json.loads(l) for l in
          (OUT / "round1_cases.jsonl").read_text().splitlines() if l.strip()]
    slowest = max(c["wall_s"] for c in r1) / 3600.0
    f = json.loads((OUT / "task0.json").read_text())["timing"]["f"]
    jobs = _round2_jobs(nu)
    rounds = int(np.ceil(len(jobs) / N_WORKERS))
    a = sp["total_h"] + rounds * slowest           # from the controls' own time
    b = sp["total_h"] + rounds * 0.9 * f           # from Part C's rate and f
    gate = max(a, b)
    print("re-projection before round 2:")
    print(f"  slowest round-1 case {slowest:.3f} h -> total {a:.3f} h")
    print(f"  Part C rate x f={f:.2f} = {0.9*f:.3f} h -> total {b:.3f} h")
    print(f"  GATE uses the larger: {gate:.3f} h against {BUDGET_H} h")
    proj = {"slowest_round1_case_h": slowest, "f": f, "rounds": rounds,
            "control_based_total_h": a, "f_based_total_h": b,
            "gate_total_h": gate, "spent": sp, "budget_h": BUDGET_H,
            "over_budget": bool(gate > BUDGET_H)}
    # NOTHING is written into results/ before a Run opens, so dirty_at_start
    # stays false. Part B main, Part C main and Part D round 2 all wrote their
    # projection first and all three recorded a dirty tree for no reason.
    # Over budget still needs a record, so the gate gets a Run of its own.
    if gate > BUDGET_H:
        with Run("e1e_part_d", "round2_gate",
                 config={"purpose": "the re-projection gate, which stopped the run",
                         **proj}) as grun:
            (OUT / "round2_projection.json").write_text(
                json.dumps(proj, indent=2) + "\n")
            grun.notes["over_budget"] = True
        raise SystemExit(f"projected {gate:.3f} h over the cap; stopping WITHOUT "
                         "starting round 2, trimming nothing (request 12, task 2)")
    print("  within cap, starting round 2\n")
    res, wall = _run(jobs, "round2", sp["remaining_h"],
                     {"stage": "arms K, M and E", "gate_total_h": gate,
                      "projection": proj, "write_after_open": "round2_projection.json"})
    _verdict(res, r1, wall)


def _verdict(r2, r1, wall) -> None:
    """Classes per arm, and the comparison with Part C's arm N."""
    import json as _json

    pc = {(_c["arm"], round(_c["delta"], 2), _c["a_um"]): _c
          for _c in _json.loads(
              (REPO_ROOT / "results" / "e1e_part_c" / "verdict.json").read_text())["cases"]}
    arms = {}
    for r in r1 + r2:
        if r.get("kind") != "case":
            continue
        arms.setdefault(f"{r['arm']}|{r['delta']:+.2f}", []).append(r)
    out = {"per_arm": {}, "delta_crit": DELTA_CRIT, "wall_h": round(wall / 3600, 4)}
    for key, cases in sorted(arms.items()):
        cs = sorted(cases, key=lambda c: c["a_um"])
        cls = [c["class"] for c in cs]
        worst = ("SILENT" if "SILENT" in cls else
                 "FLAGGED" if "FLAGGED" in cls else "ROBUST")
        out["per_arm"][key] = {
            "arm_class": worst, "classes": cls,
            "bias_pct": [100 * c["bias"] for c in cs],
            "delta": [c["misfit_delta"] for c in cs],
            "delta_over_b2": [c["delta_over_b2"] for c in cs],
            "margin_bias_points": [c["margin_bias_points"] for c in cs],
            "margin_delta": [c["margin_delta"] for c in cs],
            "SNR10": [c["SNR10"] for c in cs],
        }
    u = {k: v for k, v in out["per_arm"].items() if k.startswith("U|")}
    out["U_vs_part_C_arm_N"] = [
        {"delta": c["delta"], "a_um": c["a_um"],
         "b_U": 100 * c["bias"], "b_N": 100 * pc[("N", round(c["delta"], 2), c["a_um"])]["bias"],
         "ratio_b": c["bias"] / pc[("N", round(c["delta"], 2), c["a_um"])]["bias"],
         "delta_U": c["misfit_delta"],
         "delta_N": pc[("N", round(c["delta"], 2), c["a_um"])]["misfit_delta"],
         "ratio_delta": c["misfit_delta"] / pc[("N", round(c["delta"], 2), c["a_um"])]["misfit_delta"]}
        for c in sorted([x for x in r1 if x.get("arm") == "U"],
                        key=lambda c: (c["delta"], c["a_um"]))]
    out["cases"] = [{k: c.get(k) for k in
                     ("label", "arm", "delta", "a_um", "class", "bias",
                      "misfit_delta", "delta_ge_crit", "margin_bias_points",
                      "margin_delta", "delta_over_b2", "interval_lambda", "SNR10",
                      "n_inf_fit", "f_beta_error", "phi_fit", "amplitude_fit",
                      "active_bounds", "n_local_minima", "max_abs_residual_sigma",
                      "timed_out")} for c in r1 + r2 if c.get("kind") == "case"]
    (OUT / "verdict.json").write_text(json.dumps(out, indent=2) + "\n")
    print("\nE1e Part D, classes per arm and contrast:")
    for k, v in out["per_arm"].items():
        print(f"  {k:>16}: {v['arm_class']:>8}  b "
              f"{[f'{x:+.1f}' for x in v['bias_pct']]} %  "
              f"delta {[f'{x:.3g}' for x in v['delta']]}")
    print(f"wall {wall/3600:.3f} h")


if __name__ == "__main__":
    main()
