"""E1b phases 1-2: how much chemistry freedom does the confusion need?

See docs/EXPERIMENTS.md, E1b (DRAFT 2026-11-29). This is the screen, not the
deciding run, so it may run before approval.

The statistic is E1's: the minimum chi^2 between the alpha truth and the WHOLE
beta family, profiling every other free parameter. Converted to

    critical SNR = D(a) / sigma_crit,  sigma_crit = sigma(a) * sqrt(min chi2 / 9)

the Amide I SNR at which the two families come within 3 sigma. Tissue is 295;
E1's frozen-chemistry model gives 1.0-4.4.

Phase 1 sweeps how much freedom the beta hypothesis gets: Amide I centres by
+/- dnu, widths by a factor within [1/(1+dw), 1+dw] with dw = dnu/50. The
headline is dnu*, the freedom at which critical SNR reaches 295.

Phase 2 swaps the scatter model (exact Mie; a log-normal radius distribution)
at the ends of the sweep.

Run:  OMP_NUM_THREADS=1 .venv/bin/python -m scripts.e1b_screen [--smoke]
Writes results/e1b/screen.json, screen.png and run.json.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
import time

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from descatter.provenance import REPO_ROOT, Run

OUT = REPO_ROOT / "results" / "e1b"
RADII = [0.25, 3.0, 3.5, 4.0]
DNU_SWEEP = [0.0, 2.0, 5.0, 10.0, 20.0, 40.0]
DC_SWEEP = [0.0, 0.1, 0.3, 0.6]
DC_PLAUSIBLE = 0.3
CONDITIONS = ("raw", "preprocessed")
SCATTER_MODELS = ["ada_sphere", "mie_sphere", "ada_lognormal"]
PHASE2_DNU = [0.0, 40.0]
TISSUE_SNR = 295.0
CHI2_3SIGMA = 9.0
N_WORKERS = 14
LOGNORMAL_CV = 0.3
N_SIZE_NODES = 7
#: physical-plausibility bound on Amide I sub-band centres (DRAFT criterion)
DNU_PLAUSIBLE = 10.0
#: the gauge value E1 fixed; E1b keeps the same coordinates
N_INF = 1.40


def _beta_bands(dnu: float, shift: np.ndarray, wfac: np.ndarray, rfac: float):
    """Beta Amide I bands: centres move by up to +/- dnu, widths by a tied
    factor, and the minor/major amplitude ratio by a tied factor."""
    from descatter import physics as ph

    dw, dr = dnu / 50.0, dnu / 20.0
    maj_c = ph.BETA_MAJOR[0] + dnu * shift[0]
    min_c = ph.BETA_MINOR[0] + dnu * shift[1]
    maj_w = ph.BETA_MAJOR[1] * (1.0 + dw) ** wfac[0]
    min_w = ph.BETA_MINOR[1] * (1.0 + dw) ** wfac[1]
    ratio = ph.BETA_MINOR_RATIO * (1.0 + dr) ** rfac
    return (maj_c, maj_w), (min_c, min_w), ratio


def _spectrum(nu, f_beta, a_um, phi, amp, scatter, dnu=0.0, shift=None,
              wfac=None, rfac=0.0, dc=0.0, camp=None):
    """Apparent absorbance, with the beta Amide I optionally freed and the
    scatter model swapped. f_beta = 0 ignores dnu, since only beta moves."""
    import torch

    from descatter import physics as ph

    scale = np.ones(len(ph.FIXED_BANDS)) if (dc <= 0.0 or camp is None) \
        else 1.0 + dc * np.asarray(camp)
    bands = [(c, w, torch.as_tensor(p * float(scale[i]), dtype=ph.DTYPE))
             for i, (c, w, p, _) in enumerate(ph.FIXED_BANDS)]
    fb = torch.as_tensor(f_beta, dtype=ph.DTYPE)
    ratio = ph.BETA_MINOR_RATIO
    if dnu > 0.0 and f_beta > 0.0:
        (mc, mw), (nc, nw), ratio = _beta_bands(dnu, shift, wfac, rfac)
    else:
        mc, mw = ph.BETA_MAJOR
        nc, nw = ph.BETA_MINOR
    bands += [
        (ph.ALPHA_BAND[0], ph.ALPHA_BAND[1], (1.0 - fb) * ph.AMIDE_I_PEAK_K),
        (mc, mw, fb * ph.AMIDE_I_PEAK_K * ph.BETA_SCALE),
        (nc, nw, fb * ph.AMIDE_I_PEAK_K * ph.BETA_SCALE * ratio),
    ]
    centres = torch.tensor([b[0] for b in bands], dtype=ph.DTYPE)
    fwhm = torch.tensor([b[1] for b in bands], dtype=ph.DTYPE)
    peaks = torch.stack([torch.as_tensor(b[2], dtype=ph.DTYPE) for b in bands])

    def k_of(w):
        return amp * ph.lorentz_k(w, centres, fwhm, peaks)

    k = k_of(nu)
    n = N_INF + ph.kk_dn_extended(nu, k_of)

    if scatter == "ada_lognormal":
        s = np.sqrt(np.log(1.0 + LOGNORMAL_CV**2))
        nodes, wts = np.polynomial.hermite_e.hermegauss(N_SIZE_NODES)
        radii = a_um * np.exp(s * nodes - 0.5 * s**2)
        wts = wts / wts.sum()
        q = sum(float(w) * ph.qext_ada(nu, float(r), n, k) for r, w in zip(radii, wts))
    elif scatter == "mie_sphere":
        q = torch.as_tensor(ph.qext_mie(nu, a_um, n, k), dtype=ph.DTYPE)
    else:
        q = ph.qext_ada(nu, a_um, n, k)

    a_app, valid = ph.apparent_absorbance(q, phi)
    return a_app.numpy(), bool(valid.all())


def _job(job: dict) -> dict:
    import torch
    from scipy.optimize import minimize

    torch.set_num_threads(1)
    from descatter import infer_e1 as inf
    from descatter import physics as ph

    nu = ph.wavenumber_grid()
    nun = nu.numpy()
    sel = (nun >= 1600.0) & (nun <= 1700.0)
    a_t, cond, dnu, scatter = job["a_um"], job["condition"], job["dnu"], job["scatter"]
    dc = job["dc"]
    n_c = len(ph.FIXED_BANDS)
    sigma = ph.sigma_for_radius(a_t)
    D = sigma * TISSUE_SNR

    y0, _ = _spectrum(nu, 0.0, a_t, ph.SIGMA_PHI, 1.0, scatter)
    pre = inf.Preprocessor(nun)
    t_pp = pre(y0)
    B = inf.PRIOR_BOUNDS_GAUGE

    def cost(p):
        a, phi, amp = p[0], p[1], p[2]
        shift, wfac, rfac = p[3:5], p[5:7], p[7]
        camp = p[8:8 + n_c]
        if not (B["a_um"][0] <= a <= B["a_um"][1] and B["phi"][0] <= phi <= B["phi"][1]
                and B["amplitude"][0] <= amp <= B["amplitude"][1]
                and np.all(np.abs(shift) <= 1.0) and np.all(np.abs(wfac) <= 1.0)
                and abs(rfac) <= 1.0 and np.all(np.abs(camp) <= 1.0)):
            return 1e18
        y, ok = _spectrum(nu, 1.0, a, phi, amp, scatter, dnu, shift, wfac,
                          rfac, dc, camp)
        if not ok:
            return 1e18
        if cond == "raw":
            A = np.column_stack([y, np.ones_like(y), (nun - nun.mean()) / 1000])
            t = y0
        else:
            w = pre(y)
            A = np.column_stack([w, np.ones_like(w)])
            t = t_pp
        r = t - A @ np.linalg.lstsq(A, t, rcond=None)[0]
        return float(r @ r / sigma**2)

    # Coarse scan over the parameters with multiple basins (a, phi, Amide I
    # shifts), then L-BFGS-B over the full vector. Nelder-Mead degrades badly
    # above ~10 dimensions and left the 11 composition amplitudes untouched,
    # which looked like "composition freedom does not help" when it was only
    # the optimiser not exploring.
    best = (np.inf, None)
    for a2 in np.linspace(B["a_um"][0], B["a_um"][1], 25):
        for phi_ in (0.05, 0.15, 0.30):
            for sh in ((0.0, 0.0), (-1.0, 1.0), (1.0, -1.0)):
                p0 = [a2, phi_, 1.0, sh[0], sh[1], 0.0, 0.0, 0.0] + [0.0] * n_c
                c = cost(p0)
                if c < best[0]:
                    best = (c, p0)

    bounds = ([B["a_um"], B["phi"], B["amplitude"]]
              + [(-1.0, 1.0)] * 5 + [(-1.0, 1.0)] * n_c)
    rng = np.random.default_rng(0)
    starts = [best[1]]
    for _ in range(3):  # perturbed restarts, so the composition block is explored
        q = list(best[1])
        q[3:8] = list(np.clip(np.array(q[3:8]) + rng.normal(0, 0.5, 5), -1, 1))
        q[8:8 + n_c] = list(rng.uniform(-1, 1, n_c))
        starts.append(q)
    for s0 in starts:
        r = minimize(cost, s0, method="L-BFGS-B", bounds=bounds,
                     options={"maxiter": 3000, "maxfun": 60000, "eps": 1e-6})
        if r.fun < best[0]:
            best = (float(r.fun), list(r.x))
    for _ in range(2):  # polish
        r = minimize(cost, best[1], method="Nelder-Mead",
                     options={"maxiter": 6000, "xatol": 1e-6, "fatol": 1e-4})
        if r.fun < best[0]:
            best = (float(r.fun), list(r.x))

    min_chi2 = best[0]
    sigma_crit = sigma * np.sqrt(min_chi2 / CHI2_3SIGMA)
    return {
        "a_um": a_t, "condition": cond, "dnu": dnu, "dc": dc, "scatter": scatter,
        "sigma_AU": sigma, "D_AU": D,
        "min_chi2": min_chi2,
        "critical_snr": float(D / sigma_crit),
        "best_a_prime_um": float(best[1][0]), "best_phi": float(best[1][1]),
        "best_amp": float(best[1][2]),
        "best_centre_shifts_cm1": [float(dnu * best[1][3]), float(dnu * best[1][4])],
        "best_minor_ratio_factor": float((1.0 + dnu / 20.0) ** best[1][7]),
        "max_abs_composition_change": float(dc * np.max(np.abs(best[1][8:8 + n_c]))),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)

    radii = RADII[:2] if args.smoke else RADII
    sweep = [0.0, 40.0] if args.smoke else DNU_SWEEP
    dcs = [0.0, 0.6] if args.smoke else DC_SWEEP
    jobs = [{"a_um": a, "condition": c, "dnu": d, "dc": dc,
             "scatter": "ada_sphere", "phase": 1}
            for a in radii for c in CONDITIONS for d in sweep for dc in dcs]
    if not args.smoke:
        jobs += [{"a_um": a, "condition": c, "dnu": d, "dc": dc, "scatter": sc, "phase": 2}
                 for a in radii for c in CONDITIONS for d in PHASE2_DNU
                 for dc in (0.0, DC_PLAUSIBLE) for sc in SCATTER_MODELS[1:]]
    print(f"E1b screen: {len(jobs)} cells on {N_WORKERS} workers", flush=True)

    with Run("e1b", "screen",
             config={"status": "E1b DRAFT phases 1-2; screen, not a deciding run",
                     "radii_um": radii, "dnu_sweep_cm1": sweep,
                     "scatter_models": SCATTER_MODELS, "phase2_dnu": PHASE2_DNU,
                     "tissue_snr": TISSUE_SNR, "lognormal_cv": LOGNORMAL_CV,
                     "dnu_plausible_bound_cm1": DNU_PLAUSIBLE,
                     "n_cells": len(jobs)}) as run:
        t0 = time.perf_counter()
        ctx = mp.get_context("spawn")
        with ctx.Pool(min(N_WORKERS, len(jobs))) as pool:
            res = []
            for i, r in enumerate(pool.imap_unordered(_job, jobs), 1):
                res.append(r)
                if i % 10 == 0 or i == len(jobs):
                    print(f"  {i}/{len(jobs)}  {(time.perf_counter()-t0)/60:.1f} min",
                          flush=True)
        wall = time.perf_counter() - t0

        # dnu* : interpolate where critical SNR reaches tissue level
        dstar = {}
        for a in radii:
            for c in CONDITIONS:
                pts = sorted([r for r in res
                              if r["a_um"] == a and r["condition"] == c
                              and r["scatter"] == "ada_sphere"],
                             key=lambda r: r["dnu"])
                x = np.array([r["dnu"] for r in pts])
                y = np.array([r["critical_snr"] for r in pts])
                if y.max() >= TISSUE_SNR:
                    k = int(np.argmax(y >= TISSUE_SNR))
                    if k == 0:
                        v, how = float(x[0]), "at or below the smallest dnu swept"
                    else:
                        t = (TISSUE_SNR - y[k-1]) / (y[k] - y[k-1])
                        v, how = float(x[k-1] + t * (x[k] - x[k-1])), "interpolated"
                else:
                    sl = (y[-1] - y[-2]) / (x[-1] - x[-2]) if len(x) > 1 else 0.0
                    v = float(x[-1] + (TISSUE_SNR - y[-1]) / sl) if sl > 0 else float("inf")
                    how = "EXTRAPOLATED beyond the swept range"
                dstar[f"a{a}_{c}"] = {"dnu_star_cm1": v, "how": how,
                                      "max_critical_snr_in_sweep": float(y.max())}

        control = [r for r in res if r["dnu"] == 0.0 and r["scatter"] == "ada_sphere"]
        reachable = [r for r in res
                     if r["a_um"] in (3.0, 3.5, 4.0) and r["critical_snr"] >= 100.0
                     and r["dnu"] <= DNU_PLAUSIBLE]
        report = {
            "experiment": "E1b", "phase": "1-2 screen",
            "status": "screen, not a deciding run; phase 3 needs APPROVED",
            "criteria": {
                "reachable": "critical SNR >= 100 at a in {3, 3.5, 4} um with "
                             f"dnu <= {DNU_PLAUSIBLE} cm^-1",
                "not_reachable": "no model meets that",
            },
            "CONFUSION_REACHABLE": bool(reachable),
            "cells_meeting_reachable": reachable,
            "dnu_star": dstar,
            "control_dnu_zero": control,
            "wall_s_total": round(wall, 1),
            "cells": sorted(res, key=lambda r: (r["scatter"], r["condition"],
                                                r["a_um"], r["dnu"])),
        }
        (OUT / "screen.json").write_text(json.dumps(report, indent=2) + "\n")
        _figure(res, dstar, radii, sweep)
        run.notes["reachable"] = bool(reachable)

    print(f"\n{'scatter':>14} {'cond':>13} {'a/um':>5} {'dnu':>6} {'min chi2':>11} "
          f"{'crit SNR':>9}")
    for r in report["cells"]:
        print(f"{r['scatter']:>14} {r['condition']:>13} {r['a_um']:5.2f} {r['dnu']:6.1f} "
              f"{r['min_chi2']:11.3g} {r['critical_snr']:9.1f}")
    print(f"\ndnu* (freedom needed to reach tissue SNR {TISSUE_SNR:.0f}):")
    for k, v in dstar.items():
        print(f"  {k:>22}: {v['dnu_star_cm1']:8.1f} cm^-1  ({v['how']}; "
              f"max crit SNR in sweep {v['max_critical_snr_in_sweep']:.1f})")
    print(f"\nCONFUSION REACHABLE within dnu <= {DNU_PLAUSIBLE} cm^-1: "
          f"{bool(reachable)}")
    print(f"total wall {wall/60:.1f} min")


def _figure(res, dstar, radii, sweep) -> None:
    fig, ax = plt.subplots(1, 2, figsize=(12, 4.8), constrained_layout=True)
    for c, ls in (("raw", "-"), ("preprocessed", "--")):
        for a in radii:
            pts = sorted([r for r in res if r["a_um"] == a and r["condition"] == c
                          and r["scatter"] == "ada_sphere"], key=lambda r: r["dnu"])
            ax[0].plot([r["dnu"] for r in pts], [r["critical_snr"] for r in pts],
                       ls, marker="o", ms=4, label=f"a={a} µm, {c}")
    ax[0].axhline(TISSUE_SNR, color="C3", lw=1.2, label="tissue SNR 295")
    ax[0].axhline(100, color="C1", ls=":", lw=1, label="reachable threshold 100")
    ax[0].axvline(DNU_PLAUSIBLE, color="k", ls=":", lw=1, label="plausible Δν bound")
    ax[0].set_yscale("log"); ax[0].set_xlabel(r"chemistry freedom $\Delta\nu$ / cm$^{-1}$")
    ax[0].set_ylabel("critical SNR"); ax[0].legend(fontsize=6, ncol=2)
    ax[0].set_title("phase 1: how much chemistry freedom the confusion needs")
    ax[0].grid(alpha=0.3)

    models = sorted({r["scatter"] for r in res})
    x = np.arange(len(models))
    for j, c in enumerate(CONDITIONS):
        vals = [max([r["critical_snr"] for r in res
                     if r["scatter"] == m and r["condition"] == c] or [np.nan])
                for m in models]
        ax[1].bar(x + 0.35 * j, vals, 0.33, label=c)
    ax[1].axhline(TISSUE_SNR, color="C3", lw=1.2)
    ax[1].axhline(100, color="C1", ls=":", lw=1)
    ax[1].set_xticks(x + 0.17, models, fontsize=8)
    ax[1].set_yscale("log"); ax[1].set_ylabel("best critical SNR reached")
    ax[1].set_title("phase 2: does a richer scatter model help?")
    ax[1].legend(fontsize=8)
    fig.savefig(OUT / "screen.png", dpi=120)
    plt.close(fig)


if __name__ == "__main__":
    for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(v, "1")
    main()
