"""E1e Part E: rounds 1-3, their gates, the controls and the verdict."""

from __future__ import annotations

import json

import numpy as np

from descatter.provenance import REPO_ROOT
from scripts.e1e_part_e import (BUDGET_H, DELTA_CRIT, DELTAS, N_WORKERS, OUT,
                                PRIMARY_DELTA, RADII, _jobs_round1, _jobs_round2,
                                _jobs_round3, _run, _spent_h, phi_reference)

PART_B_SNR10 = {3.0: 317.0, 3.5: 378.0, 4.0: 375.0}
PART_D_SNR10 = {3.0: 290.0, 3.5: 298.0, 4.0: 281.0}
#: offsets in eps from G1's 0.50, by geometry name
EPS_OFFSET = {"eps_0.40": -0.10, "eps_0.45": -0.05,
              "eps_0.55": +0.05, "eps_0.60": +0.10}


def _check_controls(res):
    pb = [r for r in res if r["kind"] == "pos_bias"]
    pm = [r for r in res if r["kind"] == "pos_misfit"]
    m = [r for r in res if r.get("arm") == "M"]
    pb_ok = all(abs(100 * r.get("bias", 9) - 7.0) <= 0.1
                and r.get("misfit_delta", 9) <= 1e-3 for r in pb)
    pm_ok = all(r.get("delta_ge_crit") for r in pm)
    m_ok = all(abs(r.get("bias", 9)) < 1e-6 and r.get("misfit_delta", 9) < 0.01
               for r in m)
    rep = {
        "ALL_PASS": bool(pb_ok and pm_ok and m_ok),
        "positive_bias": {
            "requires": "b = +7.0 +/- 0.1 % and chi2 <= 1e-3, three radii",
            "exercises": "the fixed refit through the G1 aperture-aware model",
            "would_catch": "a fit that cannot move the radius with the aperture in it",
            "passes": bool(pb_ok),
            "rows": [{"a_um": r["a_um"], "bias_pct": 100 * r.get("bias", float("nan")),
                      "chi2": r.get("misfit_delta")}
                     for r in sorted(pb, key=lambda r: r["a_um"])]},
        "positive_misfit": {
            "requires": f"delta >= {DELTA_CRIT}, three radii",
            "exercises": "delta in the G1 fit model",
            "would_catch": "a delta measured from the wrong floor",
            "passes": bool(pm_ok),
            "rows": [{"a_um": r["a_um"], "delta": r.get("misfit_delta"),
                      "ge_crit": r.get("delta_ge_crit"),
                      "bias_pct": 100 * r.get("bias", float("nan"))}
                     for r in sorted(pm, key=lambda r: r["a_um"])]},
        "negative_arm_M": {
            "requires": "b = 0 and delta < 0.01, three radii",
            "exercises": "the wiring and the fast-vs-reference agreement; the truth "
                         "is a start, so it cannot test the search",
            "would_catch": "a generator/fit mismatch at the matched geometry",
            "passes": bool(m_ok),
            "note": "b = 0 and delta ~ 0 are CONSTRUCTED here, not a finding",
            "rows": [{"a_um": r["a_um"], "bias_pct": 100 * r.get("bias", float("nan")),
                      "delta": r.get("misfit_delta"), "SNR10": r.get("SNR10")}
                     for r in sorted(m, key=lambda r: r["a_um"])]},
    }
    return rep


def _eps_tolerance(arms):
    """Largest tested |offset| ROBUST per sign, given all smaller ones are too."""
    out = {}
    for sign, names in (("minus", ["eps_0.45", "eps_0.40"]),
                        ("plus", ["eps_0.55", "eps_0.60"])):
        rob, first_bad = [], None
        for nm in names:                       # smallest |offset| first
            cls = arms.get(f"E-eps:{nm}", {}).get("arm_class")
            if cls is None:
                break
            if cls == "ROBUST":
                rob.append(abs(EPS_OFFSET[nm]))
            else:
                first_bad = abs(EPS_OFFSET[nm])
                break
        out[sign] = {
            "robust_offsets": rob,
            "lower_bound": max(rob) if rob else None,
            "upper_bound": first_bad,
            "statement": (f">= {max(rob):.2f}" if rob and first_bad is None
                          else f"{max(rob):.2f} to {first_bad:.2f}" if rob
                          else f"< {first_bad:.2f}" if first_bad else "untested"),
        }
    return out


def _verdict(all_cases, wall_total):
    arms = {}
    for r in all_cases:
        if r.get("kind") != "case":
            continue
        key = r["arm"] if r["arm"] != "U" else f"U|{r['delta']:+.2f}"
        arms.setdefault(key, []).append(r)
    per = {}
    for key, cs in sorted(arms.items()):
        cs = sorted(cs, key=lambda c: c["a_um"])
        cls = [c["class"] for c in cs]
        per[key] = {
            "arm_class": ("SILENT" if "SILENT" in cls else
                          "FLAGGED" if "FLAGGED" in cls else "ROBUST"),
            "classes": cls,
            "bias_pct": [100 * c["bias"] for c in cs],
            "delta": [c["misfit_delta"] for c in cs],
            "margin_bias_points": [c["margin_bias_points"] for c in cs],
            "margin_delta": [c["margin_delta"] for c in cs],
            "delta_over_b2": [c["delta_over_b2"] for c in cs],
            "SNR10": [c["SNR10"] for c in cs],
            "phi_fit": [c["phi_fit"] for c in cs],
            "phi_error_vs_reference": [c["phi_error_vs_reference"] for c in cs],
        }
    m = per.get("M", {})
    cost = {}
    if m:
        for i, a in enumerate(RADII):
            s = m["SNR10"][i]
            cost[f"a{a}"] = {
                "SNR10": s,
                "vs_part_B": s / PART_B_SNR10[a],
                "vs_part_D": s / PART_D_SNR10[a],
                "band": ("little" if s / PART_B_SNR10[a] <= 1.25 else
                         "moderate" if s / PART_B_SNR10[a] <= 2 else "large")}
    # U at G1 against Part D's U, case by case
    pd_file = REPO_ROOT / "results" / "e1e_part_d" / "verdict.json"
    u_cmp = []
    if pd_file.exists():
        pd = {(c["arm"], round(c["delta"], 2), c["a_um"]): c
              for c in json.loads(pd_file.read_text())["cases"]}
        for c in sorted([x for x in all_cases if x.get("arm") == "U"],
                        key=lambda c: (c["delta"], c["a_um"])):
            k = ("U", round(c["delta"], 2), c["a_um"])
            if k in pd:
                u_cmp.append({"delta": c["delta"], "a_um": c["a_um"],
                              "b_E": 100 * c["bias"], "b_D": 100 * pd[k]["bias"],
                              "ratio_b": c["bias"] / pd[k]["bias"],
                              "delta_E": c["misfit_delta"],
                              "delta_D": pd[k]["misfit_delta"],
                              "ratio_delta": c["misfit_delta"] / pd[k]["misfit_delta"]})
    out = {"per_arm": per, "eps_tolerance": _eps_tolerance(per),
           "M_cost": cost, "U_vs_part_D_U": u_cmp,
           "phi_reference": phi_reference(), "delta_crit": DELTA_CRIT,
           "wall_h_total": round(wall_total, 4),
           "cases": [{k: c.get(k) for k in
                      ("label", "arm", "delta", "a_um", "class", "bias",
                       "misfit_delta", "delta_ge_crit", "margin_bias_points",
                       "margin_delta", "delta_over_b2", "interval_lambda", "SNR10",
                       "n_inf_fit", "f_beta_error", "phi_fit",
                       "phi_error_vs_reference", "amplitude_fit", "active_bounds",
                       "n_local_minima", "max_abs_residual_sigma", "timed_out")}
                     for c in all_cases if c.get("kind") == "case"],
           "refits": {c["label"]: [{"from_lambda": q["from_lambda"], "chi2": q["chi2"],
                                    "bias": q["bias"], "exit_status": q["exit_status"],
                                    "nfev": q["nfev"]} for q in c["refits"]]
                      for c in all_cases if c.get("kind") == "case"}}
    (OUT / "verdict.json").write_text(json.dumps(out, indent=2) + "\n")
    print("\nE1e Part E, classes per arm:")
    for k, v in out["per_arm"].items():
        print(f"  {k:>16}: {v['arm_class']:>8}  b {[f'{x:+.1f}' for x in v['bias_pct']]} %"
              f"  delta {[f'{x:.3g}' for x in v['delta']]}")
    print(f"\n  eps tolerance: minus {out['eps_tolerance']['minus']['statement']}, "
          f"plus {out['eps_tolerance']['plus']['statement']}")
    if cost:
        print(f"  M cost vs Part B: "
              f"{[f'{cost[f'a{a}']['vs_part_B']:.2f}x' for a in RADII]}")
    return out


def _load(rounds):
    res = []
    for r in rounds:
        f = OUT / f"{r}_cases.jsonl"
        if f.exists():
            res += [json.loads(l) for l in f.read_text().splitlines() if l.strip()]
    return res


def run_round(mode: str) -> None:
    from descatter import physics as ph

    nu = ph.wavenumber_grid()
    sp = _spent_h()
    print(f"spent {sp['total_h']:.3f} h of {BUDGET_H} h; "
          f"this round gets {sp['remaining_h']:.3f} h")

    if mode == "round1":
        res, wall = _run(_jobs_round1(nu), "round1", sp["remaining_h"],
                         {"stage": "U, M and the positive controls"})
        rep = _check_controls(res)
        (OUT / "controls.json").write_text(json.dumps(rep, indent=2) + "\n")
        print(f"\ncontrols: bias {'PASS' if rep['positive_bias']['passes'] else 'FAIL'}, "
              f"misfit {'PASS' if rep['positive_misfit']['passes'] else 'FAIL'}, "
              f"negative/M {'PASS' if rep['negative_arm_M']['passes'] else 'FAIL'}")
        for sec in ("positive_bias", "positive_misfit", "negative_arm_M"):
            for r in rep[sec]["rows"]:
                print(f"  {sec:>16} a={r['a_um']}: " +
                      ", ".join(f"{k}={v:.4g}" for k, v in r.items() if k != "a_um"
                                and isinstance(v, (int, float))))
        if not rep["ALL_PASS"]:
            raise SystemExit("a control FAILED; stopping before round 2 "
                             "(request 14, task 3)")
        return

    prev = "round1" if mode == "round2" else "round2"
    pcases = _load([prev])
    slowest = max(c["wall_s"] for c in pcases) / 3600.0
    jobs = (_jobs_round2(nu) if mode == "round2" else _jobs_round3(nu))
    rounds_n = int(np.ceil(len(jobs) / N_WORKERS))
    gate = sp["total_h"] + rounds_n * slowest
    proj = {"slowest_prev_case_h": slowest, "rounds": rounds_n,
            "spent": sp, "gate_total_h": gate, "budget_h": BUDGET_H,
            "over_budget": bool(gate > BUDGET_H)}
    print(f"gate before {mode}: slowest {prev} case {slowest:.3f} h -> "
          f"total {gate:.3f} h against {BUDGET_H} h")
    if gate > BUDGET_H:
        if mode == "round3":
            print("  E-NA NOT RUN: the projection does not fit. This is not a failure.")
            _verdict(_load(["round1", "round2"]), sp["total_h"])
            (OUT / "round3_not_run.json").write_text(json.dumps(proj, indent=2) + "\n")
            return
        raise SystemExit(f"projected {gate:.3f} h over the cap; stopping, "
                         "trimming nothing (request 14)")
    print("  within cap\n")
    res, wall = _run(jobs, mode, sp["remaining_h"],
                     {"stage": mode, "projection": proj,
                      "write_after_open": f"{mode}_projection.json"})
    done = ["round1", "round2"] + (["round3"] if mode == "round3" else [])
    _verdict(_load(done), _spent_h()["total_h"])
