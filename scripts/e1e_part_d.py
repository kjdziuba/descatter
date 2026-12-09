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
    ap_.add_argument("mode", choices=["task0", "effect"])
    args = ap_.parse_args()
    if args.mode == "effect":
        effect_corrected()
    else:
        task0()


if __name__ == "__main__":
    main()
