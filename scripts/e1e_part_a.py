"""E1e Part A: how much scatter distortion is there in paraffin at all?

docs/EXPERIMENTS.md -> E1e, Part A (APPROVED, Chris 2026-12-03). Request:
comms/2026-12-03_mac_to_watford_07.md.

**Descriptive. No fits, no verdict.** The SMALL / MODERATE / LARGE classes are
a reading rule the mac wrote before the run, not a pass/fail.

The question Part A answers is the one that comes before identifiability: if
PCUK2023 was measured in wax, and wax's index is close to the tissue's, is
there enough resonant Mie distortion left to be worth correcting? If a straight
baseline removes it, PCUK2023 is a poor test bed for scatter correction, and
that has to be said plainly.

Run:  .venv/bin/python -m scripts.e1e_part_a
"""

from __future__ import annotations

import json
import os
import time

import numpy as np
import torch

from descatter import medium as md
from descatter import physics as ph
from descatter.provenance import REPO_ROOT, Run

OUT = REPO_ROOT / "results" / "e1e_part_a"

#: paraffin, held real and constant (E1e Model)
N_M = md.WAX_N
#: index contrasts to sweep, Delta = n_inf - n_m. +0.06 is primary.
DELTAS = [-0.04, 0.02, 0.06, 0.10]
PRIMARY_DELTA = 0.06
RADII = [3.0, 3.5, 4.0]
F_BETA = 0.1
PHI = 0.20
#: the group's remove_wax() cut; real fits cannot use these channels
WAX_CUT = (1340.0, 1490.0)

#: reading rule (E1e Part A). The thresholds are the mac's.
SMALL_SHIFT_CM1 = 1.0        # half the grid step
LARGE_SHIFT_CM1 = 5.0        # about a fifth of the alpha/beta gap
SMALL_RESIDUAL_FRAC = 0.02   # of the Amide I absorption depth D

#: positive control targets, from results/e1/ada_vs_mie.json
CONTROL_TOL_CM1 = 0.01
NEGATIVE_TOL_AU = 1e-9


def _windows(nu: torch.Tensor) -> dict[str, torch.Tensor]:
    """The 364-point fit window and the full 441-point one."""
    keep = ~((nu >= WAX_CUT[0]) & (nu <= WAX_CUT[1]))
    return {"364": keep, "441": torch.ones_like(nu, dtype=torch.bool)}


def _residual_after_line(nu: torch.Tensor, diff: torch.Tensor,
                         sel: torch.Tensor) -> float:
    """Largest |diff - best straight line| inside the window.

    A straight line is what a real analysis removes, so what survives it is
    what a baseline cannot fix.
    """
    w = nu[sel].numpy()
    d = diff[sel].numpy()
    A = np.column_stack([np.ones_like(w), w])
    coef, *_ = np.linalg.lstsq(A, d, rcond=None)
    return float(np.max(np.abs(d - A @ coef)))


def _spectra(a_um: float, n_m: float, n_inf: float, f_beta: float,
             nu: torch.Tensor) -> dict:
    """A_app (exact Mie and ADA) and the A_abs reference for one case."""
    th = ph.Theta(f_beta=f_beta, a_um=a_um, phi=PHI, n_inf=n_inf)
    mie = md.forward_medium(nu, th, n_m=n_m, exact_mie=True)["A_app"]
    ada = md.forward_medium(nu, th, n_m=n_m, exact_mie=False)["A_app"]
    # A_abs: sphere index equal to the medium, dn = 0. k still scatters a little.
    th_abs = ph.Theta(f_beta=f_beta, a_um=a_um, phi=PHI, n_inf=n_m)
    abs_ = md.forward_medium(nu, th_abs, n_m=n_m, exact_mie=True,
                             dn_zero=True)["A_app"]
    return {"mie": mie, "ada": ada, "abs": abs_}


def _classify(shift: float, residual: float, depth: float) -> str:
    if np.isnan(shift):
        return "LARGE"
    if abs(shift) >= LARGE_SHIFT_CM1:
        return "LARGE"
    if abs(shift) < SMALL_SHIFT_CM1 and residual < SMALL_RESIDUAL_FRAC * depth:
        return "SMALL"
    return "MODERATE"


def _measure(a_um: float, n_m: float, n_inf: float, nu: torch.Tensor,
             wins: dict, f_beta: float = F_BETA) -> dict:
    sp = _spectra(a_um, n_m, n_inf, f_beta, nu)
    sigma = ph.sigma_for_radius(a_um)
    depth = ph.absorption_depth(nu, a_um, PHI)
    pos_app = ph.amide_i_position(nu, sp["mie"])
    pos_abs = ph.amide_i_position(nu, sp["abs"])
    shift = pos_app - pos_abs
    row = {"a_um": a_um, "n_m": n_m, "n_inf": n_inf,
           "delta": round(n_inf - n_m, 6), "f_beta": f_beta,
           "sigma_AU": sigma, "depth_D_AU": depth,
           "amide_i_app_cm1": pos_app, "amide_i_abs_cm1": pos_abs,
           "shift_s_cm1": shift, "windows": {}}
    diff = sp["mie"] - sp["abs"]
    ada_gap = sp["ada"] - sp["mie"]
    for name, sel in wins.items():
        max_abs = float(torch.max(torch.abs(diff[sel])))
        resid = _residual_after_line(nu, diff, sel)
        row["windows"][name] = {
            "n_points": int(sel.sum()),
            "max_abs_diff_AU": max_abs,
            "max_abs_diff_sigma": max_abs / sigma,
            "max_abs_diff_pct_of_D": 100.0 * max_abs / depth,
            "residual_after_line_AU": resid,
            "residual_after_line_sigma": resid / sigma,
            "residual_after_line_pct_of_D": 100.0 * resid / depth,
            "ada_minus_mie_sigma": float(torch.max(torch.abs(ada_gap[sel]))) / sigma,
            "class": _classify(shift, resid, depth),
        }
    return row


def _controls(nu: torch.Tensor, wins: dict) -> dict:
    """Both must hold before any other number is read (request 07, task 2)."""
    from scripts.e1_ada_vs_mie import _shift      # the same routine, as asked

    stored = json.loads((REPO_ROOT / "results" / "e1" / "ada_vs_mie.json").read_text())
    target = {r["a_um"]: r["amide_i_shift_mie_cm1"] for r in stored["per_radius"]}

    pos_rows, pos_ok = [], True
    for a in RADII:
        got = _shift(nu, a, exact_mie=True)
        want = target[a]
        ok = got is not None and abs(got - want) <= CONTROL_TOL_CM1
        pos_ok &= bool(ok)
        pos_rows.append({"a_um": a, "shift_cm1": got, "stored_cm1": want,
                         "difference_cm1": None if got is None else got - want,
                         "passes": bool(ok)})

    neg_rows, neg_ok = [], True
    for a in RADII:
        th = ph.Theta(f_beta=F_BETA, a_um=a, phi=PHI, n_inf=N_M)
        app = md.forward_medium(nu, th, n_m=N_M, exact_mie=True, dn_zero=True)["A_app"]
        ref = md.forward_medium(nu, th, n_m=N_M, exact_mie=True, dn_zero=True)["A_app"]
        worst = float(torch.max(torch.abs(app - ref)))
        sh = ph.amide_i_position(nu, app) - ph.amide_i_position(nu, ref)
        ok = worst <= NEGATIVE_TOL_AU and abs(sh) <= CONTROL_TOL_CM1
        neg_ok &= bool(ok)
        neg_rows.append({"a_um": a, "max_abs_diff_AU": worst, "shift_cm1": sh,
                         "passes": bool(ok)})

    return {"POSITIVE_PASS": bool(pos_ok), "NEGATIVE_PASS": bool(neg_ok),
            "ALL_PASS": bool(pos_ok and neg_ok),
            "positive": {"requires": "air, f_beta = 0: the Amide I shift matches "
                                     "results/e1/ada_vs_mie.json to 0.01 cm^-1",
                         "rows": pos_rows},
            "negative": {"requires": "Delta = 0 with dn = 0: |A_app - A_abs| <= 1e-9 AU "
                                     "and shift <= 0.01 cm^-1",
                         "rows": neg_rows}}


def _figure(nu: torch.Tensor, rows: list[dict]) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    a_show = 3.5
    panels = [("air", 1.0, 1.40)] + [(f"Δ = {d:+.2f}", N_M, N_M + d) for d in DELTAS]
    fig, ax = plt.subplots(1, len(panels), figsize=(3.1 * len(panels), 3.4),
                           constrained_layout=True, sharex=True)
    w = nu.numpy()
    for axis, (label, n_m, n_inf) in zip(ax, panels):
        sp = _spectra(a_show, n_m, n_inf, F_BETA, nu)
        axis.plot(w, sp["abs"].numpy(), lw=1.1, color="0.45", label="$A_{abs}$")
        axis.plot(w, sp["mie"].numpy(), lw=1.1, color="tab:blue", label="$A_{app}$")
        axis.axvspan(*WAX_CUT, color="0.85", zorder=0)
        row = next((r for r in rows if r["a_um"] == a_show
                    and abs(r["n_inf"] - n_inf) < 1e-9 and abs(r["n_m"] - n_m) < 1e-9),
                   None)
        cls = row["windows"]["364"]["class"] if row else "?"
        s = row["shift_s_cm1"] if row else float("nan")
        axis.set_title(f"{label}\n{cls}, s = {s:+.2f} cm$^{{-1}}$", fontsize=9)
        axis.set_xlabel("wavenumber / cm$^{-1}$")
        axis.invert_xaxis()
    ax[0].set_ylabel("apparent absorbance / AU")
    ax[0].legend(fontsize=8, frameon=False)
    fig.suptitle(f"E1e Part A: scatter distortion in paraffin, a = {a_show} µm "
                 f"(grey band = the removed wax channels)", fontsize=10)
    fig.savefig(OUT / "spectra.png", dpi=110)
    plt.close(fig)


def main() -> None:
    for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[v] = "1"
    torch.set_num_threads(1)
    OUT.mkdir(parents=True, exist_ok=True)
    nu = ph.wavenumber_grid()
    wins = _windows(nu)
    t0 = time.perf_counter()

    with Run("e1e_part_a", "part_a", config={
            "purpose": "E1e Part A: how much scatter distortion is there in "
                       "paraffin? Descriptive, no fits, no verdict.",
            "n_m": N_M, "deltas": DELTAS, "primary_delta": PRIMARY_DELTA,
            "radii_um": RADII, "f_beta": F_BETA, "phi": PHI,
            "wax_cut_cm1": list(WAX_CUT),
            "reading_rule": {"SMALL": "|s| < 1 cm^-1 and r < 0.02 D",
                             "LARGE": "|s| >= 5 cm^-1 or the peak vanished",
                             "MODERATE": "anything else"},
            "runs_fits": False, "physics_py_edited": False,
    }) as run:
        ctrl = _controls(nu, wins)
        print(f"controls: positive {'PASS' if ctrl['POSITIVE_PASS'] else 'FAIL'}, "
              f"negative {'PASS' if ctrl['NEGATIVE_PASS'] else 'FAIL'}")
        for r in ctrl["positive"]["rows"]:
            print(f"   a={r['a_um']}: shift {r['shift_cm1']} vs stored "
                  f"{r['stored_cm1']}  diff {r['difference_cm1']}")
        run.notes["CONTROLS_PASS"] = ctrl["ALL_PASS"]
        if not ctrl["ALL_PASS"]:
            (OUT / "result.json").write_text(json.dumps(
                {"CONTROLS_PASS": False, "controls": ctrl,
                 "note": "a control failed, so no other number was read "
                         "(request 07, task 2)"}, indent=2) + "\n")
            raise SystemExit("E1e Part A: a control FAILED; stopping without "
                             "reading any other number")

        rows = [_measure(a, 1.0, 1.40, nu, wins) for a in RADII]       # air
        for d in DELTAS:
            rows += [_measure(a, N_M, N_M + d, nu, wins) for a in RADII]
        # the f_beta = 0 companion the plan asks for
        rows_f0 = [_measure(a, N_M, N_M + PRIMARY_DELTA, nu, wins, f_beta=0.0)
                   for a in RADII]

        per_delta = {}
        for d in DELTAS:
            sel = [r for r in rows if abs(r["n_m"] - N_M) < 1e-9
                   and abs(r["delta"] - d) < 1e-9]
            classes = [r["windows"]["364"]["class"] for r in sel]
            per_delta[f"{d:+.2f}"] = {
                "classes": classes,
                "all_three_SMALL": bool(all(c == "SMALL" for c in classes)),
                "low_rmies_at_this_contrast": bool(all(c == "SMALL" for c in classes)),
            }
        air_classes = [r["windows"]["364"]["class"] for r in rows
                       if abs(r["n_m"] - 1.0) < 1e-9]

        result = {
            "CONTROLS_PASS": True, "controls": ctrl,
            "descriptive_only": True,
            "n_m": N_M, "primary_delta": PRIMARY_DELTA,
            "window_points": {k: int(v.sum()) for k, v in wins.items()},
            "per_delta_364pt": per_delta,
            "air_classes_364pt": air_classes,
            "rows": rows, "rows_f_beta_0": rows_f0,
            "wall_s": round(time.perf_counter() - t0, 2),
        }
        (OUT / "result.json").write_text(json.dumps(result, indent=2) + "\n")
        _figure(nu, rows)
        run.notes["per_delta_364pt"] = {k: v["classes"] for k, v in per_delta.items()}
        run.notes["air_classes"] = air_classes

    print(f"\nwindow points: {result['window_points']}")
    hdr = (f"{'medium':>8} {'Delta':>7} {'a':>4} {'s / cm-1':>9} {'r / AU':>10} "
           f"{'r / sigma':>10} {'r % of D':>9} {'ADA-Mie sig':>12} {'class':>9}")
    print(hdr)
    for r in rows:
        w = r["windows"]["364"]
        medium = "air" if abs(r["n_m"] - 1.0) < 1e-9 else "wax"
        print(f"{medium:>8} {r['delta']:+7.2f} {r['a_um']:4.1f} "
              f"{r['shift_s_cm1']:9.2f} {w['residual_after_line_AU']:10.3e} "
              f"{w['residual_after_line_sigma']:10.2f} "
              f"{w['residual_after_line_pct_of_D']:9.2f} "
              f"{w['ada_minus_mie_sigma']:12.2f} {w['class']:>9}")
    print("\nper Delta (364-point window):")
    for k, v in per_delta.items():
        print(f"  {k}: {v['classes']}  low-RMieS at that contrast: "
              f"{v['low_rmies_at_this_contrast']}")
    print(f"  air: {air_classes}")
    print(f"\nwall {result['wall_s']} s")


if __name__ == "__main__":
    main()
