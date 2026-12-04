"""E1e Part A extra x1: what survives EMSC, and what is left at Delta = 0?

docs/EXPERIMENTS.md -> E1e -> "Part A extra x1" (registered 2026-12-04 before
any run; Chris approved 2026-12-04, "do both, cheap checks and expensive runs
too"). Request: comms/2026-12-04_mac_to_watford_08.md.

**Descriptive. No fits, no verdict.** Part A's stored results do not change.

Three questions:
1. How much paraffin distortion survives a basic EMSC correction when the
   reference IS the true chemistry? That is EMSC's best case, so a case that
   is not removable here cannot be removed by basic EMSC at all.
2. What is left at Delta = 0, where only the Kramers-Kronig dispersion gives
   contrast, and at |Delta| = 0.01?
3. Part A's controls, rebuilt so they exercise E1e's own code. Part A's
   positive control ran E1's `forward` and never touched `medium.py`, and its
   negative control compared a call with itself.

Run:  .venv/bin/python -m scripts.e1e_part_a_x1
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
from scripts.e1e_part_a import (N_M, PHI, SMALL_RESIDUAL_FRAC, SMALL_SHIFT_CM1,
                                WAX_CUT, _classify, _residual_after_line, _spectra,
                                _windows)

OUT = REPO_ROOT / "results" / "e1e_part_a_x1"
ADA_VS_MIE = REPO_ROOT / "results" / "e1" / "ada_vs_mie.json"

DELTAS = [-0.04, -0.01, 0.0, 0.01, 0.02, 0.06, 0.10]
PRIMARY_DELTA = 0.06
RADII = [3.0, 3.5, 4.0]
F_BETA = 0.1

#: REMOVABLE if |s_E| < 1 cm^-1 and r_E < 0.02 D (the mac's rule, pre-registered)
REMOVABLE_SHIFT_CM1 = SMALL_SHIFT_CM1
REMOVABLE_RESIDUAL_FRAC = SMALL_RESIDUAL_FRAC


def _u(nu: torch.Tensor) -> np.ndarray:
    """u = (nu - 1375)/425, running -1 to 1 over 950-1800 cm^-1."""
    return (nu.numpy() - 1375.0) / 425.0


def _emsc(nu: torch.Tensor, app: torch.Tensor, abs_: torch.Tensor,
          sel: torch.Tensor, order: int) -> dict:
    """Least squares A_app ~ b*A_abs + c0 + c1 u + ... over the window.

    The reference is the true chemistry, which no real analysis has. This is
    EMSC's best case by construction.
    """
    u = _u(nu)
    cols = [abs_.numpy()] + [u ** p for p in range(order + 1)]
    A = np.column_stack(cols)
    y = app.numpy()
    s = sel.numpy()
    coef, *_ = np.linalg.lstsq(A[s], y[s], rcond=None)
    fitted = A @ coef
    resid = y - fitted
    b = float(coef[0])
    baseline = A[:, 1:] @ coef[1:]
    corr = (y - baseline) / b if b != 0 else np.full_like(y, np.nan)
    return {"b": b, "coef": [float(c) for c in coef],
            "max_abs_resid_AU": float(np.max(np.abs(resid[s]))),
            "corrected": torch.as_tensor(corr, dtype=ph.DTYPE)}


def _measure(a_um: float, n_m: float, n_inf: float, nu: torch.Tensor,
             wins: dict, f_beta: float = F_BETA,
             app_override: torch.Tensor | None = None,
             abs_override: torch.Tensor | None = None) -> dict:
    """Part A's s and r, plus the EMSC measures. One function for every case,
    the controls included, so a control exercises what the cases exercise."""
    if app_override is None:
        sp = _spectra(a_um, n_m, n_inf, f_beta, nu)
        app, abs_ = sp["mie"], sp["abs"]
    else:
        app, abs_ = app_override, abs_override
    sigma = ph.sigma_for_radius(a_um)
    depth = ph.absorption_depth(nu, a_um, PHI)
    pos_abs = ph.amide_i_position(nu, abs_)
    s = ph.amide_i_position(nu, app) - pos_abs
    diff = app - abs_
    row = {"a_um": a_um, "n_m": n_m, "n_inf": n_inf,
           "delta": round(n_inf - n_m, 6), "f_beta": f_beta,
           "sigma_AU": sigma, "depth_D_AU": depth, "shift_s_cm1": s,
           "windows": {}}
    for name, sel in wins.items():
        r = _residual_after_line(nu, diff, sel)
        q = _emsc(nu, app, abs_, sel, order=2)
        q4 = _emsc(nu, app, abs_, sel, order=4)
        s_e = ph.amide_i_position(nu, q["corrected"]) - pos_abs
        s_e4 = ph.amide_i_position(nu, q4["corrected"]) - pos_abs
        removable = (not np.isnan(s_e)
                     and abs(s_e) < REMOVABLE_SHIFT_CM1
                     and q["max_abs_resid_AU"] < REMOVABLE_RESIDUAL_FRAC * depth)
        row["windows"][name] = {
            "n_points": int(sel.sum()),
            "r_AU": r, "r_sigma": r / sigma, "r_pct_of_D": 100.0 * r / depth,
            "r_E_AU": q["max_abs_resid_AU"],
            "r_E_sigma": q["max_abs_resid_AU"] / sigma,
            "r_E_pct_of_D": 100.0 * q["max_abs_resid_AU"] / depth,
            "s_E_cm1": s_e, "b": q["b"],
            "r_E4_AU": q4["max_abs_resid_AU"],
            "r_E4_pct_of_D": 100.0 * q4["max_abs_resid_AU"] / depth,
            "s_E4_cm1": s_e4, "b4": q4["b"],
            "part_a_class": _classify(s, r, depth),
            "REMOVABLE": "REMOVABLE" if removable else "NOT REMOVABLE",
        }
    return row


def _controls(nu: torch.Tensor, wins: dict) -> dict:
    """Rebuilt so each one exercises E1e's code and could actually fail."""
    stored = json.loads(ADA_VS_MIE.read_text())
    target = {r["a_um"]: r["amide_i_shift_mie_cm1"] for r in stored["per_radius"]}

    # Positive 1: E1e's own A_app path in air, against E1's stored shifts.
    # Exercises medium.forward_medium and amide_i_position. Part A's version
    # called E1's _shift, which runs ph.forward and never enters medium.py.
    ref_pos = ph.amide_i_position(
        nu, ph.forward(nu, ph.Theta(f_beta=0.0, a_um=1e-4, phi=PHI),
                       exact_mie=False)["A_app"])
    p1_rows, p1_ok = [], True
    for a in RADII:
        app = md.forward_medium(nu, ph.Theta(f_beta=0.0, a_um=a, phi=PHI, n_inf=1.40),
                                n_m=1.0, exact_mie=True)["A_app"]
        got = ph.amide_i_position(nu, app) - ref_pos
        ok = abs(got - target[a]) <= 0.01
        p1_ok &= bool(ok)
        p1_rows.append({"a_um": a, "shift_cm1": got, "stored_cm1": target[a],
                        "difference_cm1": got - target[a], "passes": bool(ok)})

    # Positive 2: the EMSC measure must fire in air. A scale and a quadratic
    # cannot undo a 33 cm^-1 band shift, so a small residual here means the
    # EMSC fit is broken. Exercises _emsc and the r_E path.
    air = _measure(3.5, 1.0, 1.40, nu, wins)
    w = air["windows"]["364"]
    p2_ok = w["r_E_AU"] >= 0.02 * air["depth_D_AU"]

    # Negative: a spectrum differing from the chemistry ONLY by scale and
    # baseline must not register as distortion. A real change, unlike Part A's
    # negative control which compared a call with itself.
    u = _u(nu)
    neg_rows, neg_ok = [], True
    for a in RADII:
        sp = _spectra(a, N_M, N_M + PRIMARY_DELTA, F_BETA, nu)
        abs_ = sp["abs"]
        a_neg = 1.2 * abs_ + torch.as_tensor(0.01 + 0.02 * u + 0.01 * u**2,
                                             dtype=ph.DTYPE)
        a_lin = 1.2 * abs_ + torch.as_tensor(0.01 + 0.02 * u, dtype=ph.DTYPE)
        rn = _measure(a, N_M, N_M + PRIMARY_DELTA, nu, wins,
                      app_override=a_neg, abs_override=abs_)["windows"]["364"]
        rl = _measure(a, N_M, N_M + PRIMARY_DELTA, nu, wins,
                      app_override=a_lin, abs_override=abs_)
        ok = (rn["r_E_AU"] <= 1e-9 and abs(rn["s_E_cm1"]) <= 0.01
              and abs(rl["shift_s_cm1"]) <= 0.01)
        neg_ok &= bool(ok)
        neg_rows.append({"a_um": a, "r_E_AU": rn["r_E_AU"], "s_E_cm1": rn["s_E_cm1"],
                         "b_recovered": rn["b"], "linear_s_cm1": rl["shift_s_cm1"],
                         "passes": bool(ok)})

    return {
        "ALL_PASS": bool(p1_ok and p2_ok and neg_ok),
        "positive_1": {
            "requires": "E1e's own A_app path in air reproduces E1's stored "
                        "amide_i_shift_mie_cm1 to 0.01 cm^-1",
            "exercises": "medium.forward_medium (exact Mie, n_m = 1) and "
                         "physics.amide_i_position",
            "would_catch": "a wrong medium reduction, a wrong peak measure, or an "
                           "A_app path that does not reduce to E1's model in air",
            "passes": bool(p1_ok), "rows": p1_rows},
        "positive_2": {
            "requires": "air at a = 3.5: r_E >= 0.02 D",
            "exercises": "the EMSC least squares and the r_E path",
            "would_catch": "an EMSC fit that reports a small residual on a "
                           "33 cm^-1 band shift, which a scale and a quadratic "
                           "cannot undo",
            "passes": bool(p2_ok), "r_E_AU": w["r_E_AU"],
            "threshold_AU": 0.02 * air["depth_D_AU"],
            "r_E_pct_of_D": w["r_E_pct_of_D"]},
        "negative": {
            "requires": "A_neg = 1.2 A_abs + 0.01 + 0.02u + 0.01u^2 gives "
                        "r_E <= 1e-9 AU and |s_E| <= 0.01 cm^-1; A_lin gives "
                        "|s| <= 0.01 cm^-1",
            "exercises": "the same _measure path as the cases, end to end",
            "would_catch": "an EMSC model that cannot represent a scale plus a "
                           "quadratic, or a peak measure sensitive to scaling or "
                           "a linear baseline",
            "passes": bool(neg_ok), "rows": neg_rows},
    }


def _figure(nu: torch.Tensor, rows: list[dict]) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    a_show = 3.5
    show = [0.0, 0.02, 0.06]
    fig, ax = plt.subplots(1, len(show), figsize=(4.4 * len(show), 3.6),
                           constrained_layout=True)
    w = nu.numpy()
    wins = _windows(nu)
    for axis, d in zip(ax, show):
        sp = _spectra(a_show, N_M, N_M + d, F_BETA, nu)
        q = _emsc(nu, sp["mie"], sp["abs"], wins["364"], order=2)
        row = next(r for r in rows if r["a_um"] == a_show
                   and abs(r["delta"] - d) < 1e-9 and abs(r["n_m"] - N_M) < 1e-9)
        rw = row["windows"]["364"]
        axis.plot(w, sp["abs"].numpy(), lw=1.2, color="0.4", label="$A_{abs}$")
        axis.plot(w, sp["mie"].numpy(), lw=1.0, color="tab:blue", label="$A_{app}$")
        axis.plot(w, q["corrected"].numpy(), lw=1.0, color="tab:red", ls="--",
                  label="$A_{corr}$ (EMSC)")
        axis.axvspan(*WAX_CUT, color="0.88", zorder=0)
        axis.set_title(f"Δ = {d:+.2f}  —  {rw['REMOVABLE']}\n"
                       f"$s$ = {row['shift_s_cm1']:+.2f}, $s_E$ = {rw['s_E_cm1']:+.2f} cm$^{{-1}}$, "
                       f"$r_E$ = {rw['r_E_pct_of_D']:.1f} % of D", fontsize=9)
        axis.set_xlabel("wavenumber / cm$^{-1}$")
        axis.invert_xaxis()
    ax[0].set_ylabel("apparent absorbance / AU")
    ax[0].legend(fontsize=8, frameon=False)
    fig.suptitle(f"E1e Part A x1: what basic EMSC removes, oracle reference, "
                 f"a = {a_show} µm", fontsize=10)
    fig.savefig(OUT / "emsc.png", dpi=110)
    plt.close(fig)


def main() -> None:
    for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[v] = "1"
    torch.set_num_threads(1)
    OUT.mkdir(parents=True, exist_ok=True)
    nu = ph.wavenumber_grid()
    wins = _windows(nu)
    t0 = time.perf_counter()

    with Run("e1e_part_a_x1", "x1", config={
            "purpose": "E1e Part A extra x1: what survives basic EMSC with an "
                       "oracle reference, what is left at Delta = 0, and Part A's "
                       "controls rebuilt to exercise E1e's code",
            "labelled_extra": True, "runs_fits": False,
            "changes_part_a": False,
            "n_m": N_M, "deltas": DELTAS, "primary_delta": PRIMARY_DELTA,
            "radii_um": RADII, "f_beta": F_BETA,
            "emsc": "A_app ~ b*A_abs + c0 + c1 u + c2 u^2, u = (nu-1375)/425, "
                    "oracle reference (the true chemistry); quartic reported too",
            "removable_rule": "|s_E| < 1 cm^-1 and r_E < 0.02 D",
            "caveat": "no real analysis has the true chemistry as its reference, "
                      "so this is EMSC's best case",
    }) as run:
        run.add_data_file(ADA_VS_MIE)

        ctrl = _controls(nu, wins)
        print(f"controls: positive1 {'PASS' if ctrl['positive_1']['passes'] else 'FAIL'}, "
              f"positive2 {'PASS' if ctrl['positive_2']['passes'] else 'FAIL'}, "
              f"negative {'PASS' if ctrl['negative']['passes'] else 'FAIL'}")
        for r in ctrl["positive_1"]["rows"]:
            print(f"   P1 a={r['a_um']}: {r['shift_cm1']:.3f} vs stored "
                  f"{r['stored_cm1']:.3f}, diff {r['difference_cm1']:+.4f}")
        p2 = ctrl["positive_2"]
        print(f"   P2 air a=3.5: r_E {p2['r_E_AU']:.4e} AU vs threshold "
              f"{p2['threshold_AU']:.4e} ({p2['r_E_pct_of_D']:.1f} % of D)")
        for r in ctrl["negative"]["rows"]:
            print(f"   N  a={r['a_um']}: r_E {r['r_E_AU']:.2e} AU, s_E "
                  f"{r['s_E_cm1']:+.2e}, b {r['b_recovered']:.6f}, "
                  f"linear s {r['linear_s_cm1']:+.2e}")
        run.notes["CONTROLS_PASS"] = ctrl["ALL_PASS"]
        if not ctrl["ALL_PASS"]:
            (OUT / "result.json").write_text(json.dumps(
                {"CONTROLS_PASS": False, "controls": ctrl,
                 "note": "a control failed, so no other number was read, and "
                         "request 09 must not start"}, indent=2) + "\n")
            raise SystemExit("E1e x1: a control FAILED; stopping, and request 09 "
                             "must not start")

        rows = [_measure(a, 1.0, 1.40, nu, wins) for a in RADII]
        for d in DELTAS:
            rows += [_measure(a, N_M, N_M + d, nu, wins) for a in RADII]

        per_delta = {}
        for d in DELTAS:
            sel = [r for r in rows if abs(r["n_m"] - N_M) < 1e-9
                   and abs(r["delta"] - d) < 1e-9]
            rem = [r["windows"]["364"]["REMOVABLE"] for r in sel]
            per_delta[f"{d:+.2f}"] = {
                "part_a_classes": [r["windows"]["364"]["part_a_class"] for r in sel],
                "removable": rem,
                "removable_by_basic_emsc_at_this_contrast":
                    bool(all(x == "REMOVABLE" for x in rem)),
            }

        result = {"CONTROLS_PASS": True, "controls": ctrl,
                  "descriptive_only": True, "n_m": N_M,
                  "primary_delta": PRIMARY_DELTA,
                  "window_points": {k: int(v.sum()) for k, v in wins.items()},
                  "per_delta_364pt": per_delta, "rows": rows,
                  "wall_s": round(time.perf_counter() - t0, 2)}
        (OUT / "result.json").write_text(json.dumps(result, indent=2) + "\n")
        _figure(nu, rows)
        run.notes["per_delta"] = {k: v["removable"] for k, v in per_delta.items()}

    print(f"\n{'medium':>7} {'Delta':>6} {'a':>4} {'s':>7} {'r %D':>7} {'r_E %D':>7} "
          f"{'s_E':>7} {'b':>7} {'r_E4 %D':>8} {'s_E4':>7} {'PartA':>9} {'EMSC':>14}")
    for r in rows:
        w = r["windows"]["364"]
        m = "air" if abs(r["n_m"] - 1.0) < 1e-9 else "wax"
        print(f"{m:>7} {r['delta']:+6.2f} {r['a_um']:4.1f} {r['shift_s_cm1']:7.2f} "
              f"{w['r_pct_of_D']:7.2f} {w['r_E_pct_of_D']:7.2f} {w['s_E_cm1']:7.2f} "
              f"{w['b']:7.3f} {w['r_E4_pct_of_D']:8.2f} {w['s_E4_cm1']:7.2f} "
              f"{w['part_a_class']:>9} {w['REMOVABLE']:>14}")
    print("\nper Delta (364-point window): removable by basic EMSC at that contrast?")
    for k, v in per_delta.items():
        print(f"  {k}: {v['removable_by_basic_emsc_at_this_contrast']}  {v['removable']}")
    print(f"\nwall {result['wall_s']} s")


if __name__ == "__main__":
    main()
