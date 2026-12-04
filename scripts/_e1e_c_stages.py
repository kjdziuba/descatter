"""E1e Part C: the projection, controls, re-projection gate, main and figure."""

from __future__ import annotations

import json
import time

import numpy as np

from descatter.provenance import REPO_ROOT
from scripts.e1e_part_c import (BUDGET_H, DELTAS, N_M, N_WORKERS, OUT, PRIMARY_DELTA,
                                RADII, SEED_BASE, _jobs_main, _run, generate)
from scripts.e1e_part_b import DELTA_CRIT, PHI_TRUE, _window

PART_B = REPO_ROOT / "results" / "e1e_part_b"
#: Part B main's measured rate at 18-way, paraffin exact Mie, 364 points
PART_B_S_PER_LAMBDA = 228.5
N_LAMBDAS = 15
SINE_PERIOD_CM1 = 50.0


def _spent_h() -> dict:
    out = {"task0_h": 0.0, "controls_h": 0.0}
    t0 = OUT / "task0" / "run.json"
    if t0.exists():
        out["task0_h"] = json.loads(t0.read_text())["notes"].get("wall_h", 0.0)
    cj = OUT / "controls" / "run.json"
    if cj.exists():
        out["controls_h"] = json.loads(cj.read_text())["notes"].get("wall_h", 0.0)
    out["total_h"] = out["task0_h"] + out["controls_h"]
    out["remaining_h"] = BUDGET_H - out["total_h"]
    return out


def _null_data_check() -> dict:
    """Each generator at its null reproduces Part B's data to <= 0.001 sigma."""
    import torch

    from descatter import medium as md
    from descatter import physics as ph

    nu = ph.wavenumber_grid()
    rows, ok = [], True
    for a in RADII:
        sigma = ph.sigma_for_radius(a)
        ref = generate(nu, a, "null", PRIMARY_DELTA)
        for arm, level in (("P", 0.0), ("N", 0.0)):
            got = generate(nu, a, arm, PRIMARY_DELTA, level=level)
            d = float(np.max(np.abs(got - ref)) / sigma)
            ok &= d <= 0.001
            rows.append({"arm": arm, "a_um": a, "max_abs_diff_sigma": d,
                         "passes": bool(d <= 0.001)})
    return {"passes": bool(ok), "rows": rows,
            "requires": "each generator at its null (s -> 0, NA -> 0) reproduces "
                        "Part B's data to <= 0.001 sigma at every point",
            "exercises": "the generator wiring and the medium reduction inside it",
            "would_catch": "a generator that changes the data at its null setting, "
                           "or a wrong n_m passed into the reduction"}


def _control_jobs() -> list[dict]:
    """3 null cases and 3 sinusoid cases, all at the primary contrast."""
    import torch

    from descatter import physics as ph

    nu = ph.wavenumber_grid()
    jobs = []
    for i, a in enumerate(RADII):
        jobs.append({"kind": "neg", "arm": "null", "delta": PRIMARY_DELTA, "a_um": a,
                     "label": f"neg_a{a}", "seed": SEED_BASE + 900 + i,
                     "data": generate(nu, a, "null", PRIMARY_DELTA).tolist()})
    for i, a in enumerate(RADII):
        sigma = ph.sigma_for_radius(a)
        base = generate(nu, a, "null", PRIMARY_DELTA)
        sine = sigma * np.sin(2 * np.pi * nu.numpy() / SINE_PERIOD_CM1)
        jobs.append({"kind": "pos", "arm": "null", "delta": PRIMARY_DELTA, "a_um": a,
                     "label": f"pos_a{a}", "seed": SEED_BASE + 950 + i,
                     "data": (base + sine).tolist()})
    return jobs


def run_controls() -> None:
    sp = _spent_h()
    jobs = _control_jobs()
    n_main = len(_jobs_main())
    case_h = N_LAMBDAS * PART_B_S_PER_LAMBDA / 3600.0
    proj = (sp["total_h"]
            + int(np.ceil(len(jobs) / N_WORKERS)) * case_h
            + int(np.ceil(n_main / N_WORKERS)) * case_h)
    print(f"projection before the controls (task 0's time + Part B's rate):")
    print(f"  task 0 spent          {sp['task0_h']:.3f} h")
    print(f"  one case at {PART_B_S_PER_LAMBDA} s/lambda x {N_LAMBDAS} = {case_h:.3f} h")
    print(f"  controls {len(jobs)} jobs -> 1 round, main {n_main} -> 1 round")
    print(f"  TOTAL {proj:.3f} h against the {BUDGET_H} h cap")
    OUT.mkdir(parents=True, exist_ok=True)
    if proj > BUDGET_H:
        (OUT / "projection.json").write_text(json.dumps(
            {"projected_total_h": proj, "budget_h": BUDGET_H, "over": True,
             "spent": sp}, indent=2) + "\n")
        raise SystemExit(f"projected {proj:.3f} h over the cap; stopping, "
                         "trimming nothing (request 10, task 2)")
    print("  within cap\n")

    nullchk = _null_data_check()
    print(f"null-data check: {'PASS' if nullchk['passes'] else 'FAIL'}  "
          f"(worst {max(r['max_abs_diff_sigma'] for r in nullchk['rows']):.3e} sigma)")
    if not nullchk["passes"]:
        raise SystemExit("the null-data check FAILED; stopping")

    res, wall = _run(jobs, "controls", sp["remaining_h"],
                     {"projection_before_controls_h": proj,
                      "null_data_check": nullchk})
    neg = [r for r in res if r["kind"] == "neg"]
    pos = [r for r in res if r["kind"] == "pos"]
    neg_ok = all(abs(r.get("bias", 9)) < 0.005 and r.get("misfit_delta", 9) < 0.01
                 for r in neg)
    pos_ok = all(r.get("delta_ge_crit") for r in pos)
    rep = {
        "ALL_PASS": bool(nullchk["passes"] and neg_ok and pos_ok),
        "null_data_check": nullchk,
        "negative": {"passes": bool(neg_ok),
                     "requires": "|b| < 0.5 % and delta < 0.01 at all three radii",
                     "exercises": "the whole pipeline: generators, profile, the "
                                  "fixed refit, delta and the class",
                     "would_catch": "a pipeline that biases the radius, or a refit "
                                    "that pushes a correct fit off. The truth is a "
                                    "start, so it cannot test the search; T1-T2 do",
                     "rows": [{"a_um": r["a_um"], "bias": r.get("bias"),
                               "delta": r.get("misfit_delta"),
                               "n_local_minima": r.get("n_local_minima")}
                              for r in sorted(neg, key=lambda r: r["a_um"])]},
        "positive_misfit": {"passes": bool(pos_ok),
                            "requires": f"delta >= delta_crit {DELTA_CRIT} at all "
                                        "three radii",
                            "exercises": "the delta computation and the flag",
                            "would_catch": "a delta measured from the wrong floor, "
                                           "or a fit that absorbs structure it "
                                           "should not",
                            "sine": f"1 sigma, period {SINE_PERIOD_CM1} cm^-1",
                            "rows": [{"a_um": r["a_um"], "delta": r.get("misfit_delta"),
                                      "delta_ge_crit": r.get("delta_ge_crit"),
                                      "bias": r.get("bias")}
                                     for r in sorted(pos, key=lambda r: r["a_um"])]},
        "wall_h": round(wall / 3600, 4),
    }
    (OUT / "controls.json").write_text(json.dumps(rep, indent=2) + "\n")
    print(f"\ncontrols: negative {'PASS' if neg_ok else 'FAIL'}, "
          f"positive {'PASS' if pos_ok else 'FAIL'}  ({wall/3600:.3f} h)")
    for r in rep["negative"]["rows"]:
        print(f"  neg a={r['a_um']}: b {100*r['bias']:+.4f} %, delta {r['delta']:.3e}")
    for r in rep["positive_misfit"]["rows"]:
        print(f"  pos a={r['a_um']}: delta {r['delta']:.4g} "
              f">= {DELTA_CRIT}? {r['delta_ge_crit']}")
    if not rep["ALL_PASS"]:
        raise SystemExit("a control FAILED; stopping (request 10, task 3)")


def run_main() -> None:
    sp = _spent_h()
    if sp["controls_h"] <= 0:
        raise SystemExit("main needs the controls' run.json; run the controls first")
    ctrl = [json.loads(l) for l in
            (OUT / "controls_cases.jsonl").read_text().splitlines() if l.strip()]
    slowest_ctrl = max(c["wall_s"] for c in ctrl) / 3600.0
    partb_case = N_LAMBDAS * PART_B_S_PER_LAMBDA / 3600.0
    jobs = _jobs_main()
    rounds = int(np.ceil(len(jobs) / N_WORKERS))
    a = sp["total_h"] + rounds * slowest_ctrl
    b = sp["total_h"] + rounds * partb_case
    gate = max(a, b)
    print("re-projection before main:")
    print(f"  slowest control case {slowest_ctrl:.3f} h -> total {a:.3f} h")
    print(f"  Part B main's rate   {partb_case:.3f} h -> total {b:.3f} h")
    print(f"  GATE uses the larger: {gate:.3f} h against {BUDGET_H} h")
    (OUT / "main_projection.json").write_text(json.dumps(
        {"slowest_control_case_h": slowest_ctrl, "part_b_case_h": partb_case,
         "rounds": rounds, "control_based_total_h": a, "part_b_based_total_h": b,
         "gate_total_h": gate, "budget_h": BUDGET_H, "spent": sp,
         "over_budget": bool(gate > BUDGET_H)}, indent=2) + "\n")
    if gate > BUDGET_H:
        raise SystemExit(f"projected {gate:.3f} h over the cap; stopping WITHOUT "
                         "starting main, trimming nothing (request 10, task 4)")
    print("  within cap, starting main\n")

    res, wall = _run(jobs, "main", sp["remaining_h"],
                     {"reprojection": {"gate_total_h": gate}})
    _verdict(res, wall)


def _verdict(res, wall) -> None:
    per = {}
    for arm in ("P", "N"):
        for d in DELTAS:
            sel = sorted([r for r in res if r["arm"] == arm
                          and abs(r["delta"] - d) < 1e-9], key=lambda r: r["a_um"])
            classes = [r.get("class") for r in sel]
            worst = "SILENT" if "SILENT" in classes else (
                "FLAGGED" if "FLAGGED" in classes else "ROBUST")
            per[f"{arm}{d:+.2f}"] = {
                "classes": classes, "arm_class": worst,
                "bias_pct": [100 * r.get("bias", float("nan")) for r in sel],
                "delta": [r.get("misfit_delta") for r in sel],
                "SNR10": [r.get("SNR10") for r in sel],
            }
    prim = {arm: per[f"{arm}{PRIMARY_DELTA:+.2f}"]["arm_class"] for arm in ("P", "N")}
    overall = ("survives" if all(v == "ROBUST" for v in prim.values())
               else "fails silently" if "SILENT" in prim.values() else "mixed")
    differs = {arm: len({per[f"{arm}{d:+.2f}"]["arm_class"] for d in DELTAS}) > 1
               for arm in ("P", "N")}
    out = {"PRIMARY_DELTA": PRIMARY_DELTA, "primary_classes": prim,
           "OVERALL": overall, "per_arm_contrast": per,
           "class_differs_between_contrasts": differs,
           "depends_on_unmeasured_contrast": bool(any(differs.values())),
           "delta_crit": DELTA_CRIT, "wall_h": round(wall / 3600, 4),
           "cases": [{k: r.get(k) for k in
                      ("label", "arm", "delta", "a_um", "class", "bias",
                       "misfit_delta", "delta_ge_crit", "interval_lambda",
                       "interval_contains_1", "SNR10", "n_inf_fit", "f_beta_error",
                       "active_bounds", "n_local_minima", "max_abs_residual_sigma",
                       "timed_out")} for r in res],
           "refits": {r["label"]: [{"from_lambda": q["from_lambda"], "chi2": q["chi2"],
                                    "bias": q["bias"], "exit_status": q["exit_status"],
                                    "nfev": q["nfev"]} for q in r["refits"]]
                      for r in res}}
    (OUT / "verdict.json").write_text(json.dumps(out, indent=2) + "\n")
    print(f"\nE1e Part C at the primary Delta +0.06: {overall.upper()}")
    for arm in ("P", "N"):
        for d in DELTAS:
            v = per[f"{arm}{d:+.2f}"]
            print(f"  {arm} Delta {d:+.2f}: {v['arm_class']:>8}  "
                  f"{[f'{x:+.1f}' for x in v['bias_pct']]} %  "
                  f"delta {[f'{x:.2g}' for x in v['delta']]}")
    print(f"  class differs between contrasts: {differs}")
    print(f"wall {wall/3600:.3f} h")


def figure() -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    rows = [json.loads(l) for l in
            (OUT / "main_cases.jsonl").read_text().splitlines() if l.strip()]
    fig, ax = plt.subplots(1, 2, figsize=(12.5, 4.4), constrained_layout=True)
    colours = {3.0: "tab:blue", 3.5: "tab:orange", 4.0: "tab:green"}
    styles = {-0.04: ":", 0.06: "-", 0.10: "--"}
    for axis, arm, title in ((ax[0], "P", "P: size spread, s = 10 %"),
                             (ax[1], "N", "N: aperture, NA = 0.62")):
        for r in sorted([x for x in rows if x["arm"] == arm],
                        key=lambda r: (r["delta"], r["a_um"])):
            axis.plot(r["lambdas"], np.clip(r["dchi2"], 0, 20),
                      color=colours[r["a_um"]], ls=styles[round(r["delta"], 2)],
                      lw=1.1, label=f"Δ{r['delta']:+.2f}, a={r['a_um']}"
                      if r["a_um"] == 3.5 else None)
        axis.axhline(2.706, color="k", lw=0.8)
        axis.axvspan(0.9, 1.1, color="0.9", zorder=0)
        axis.set_ylim(0, 20)
        axis.set_xlabel("λ  =  a / a$_{true}$")
        axis.set_title(title, fontsize=10)
        axis.legend(fontsize=7, frameon=False, ncol=2)
    ax[0].set_ylabel("Δχ²  (clipped at 20)")
    fig.suptitle("E1e Part C: model error in paraffin. Linear axis, clipped at 20; "
                 "line at Δχ² = 2.706.", fontsize=10)
    fig.savefig(OUT / "profiles.png", dpi=110)
    plt.close(fig)
    print(f"wrote {OUT / 'profiles.png'}")
