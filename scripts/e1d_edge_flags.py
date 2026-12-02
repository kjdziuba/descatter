"""Amendment 3, item 3: for every E1d case say whether the profile railed.

Three flags, all derivable from what each case already records:
  grid_edge     the best grid point is the first or last lambda
  refit_outside the free-a refit left [2/3, 4/3] (its own bound is a in
                [0.1875, 12] um, so it is free to leave the grid's range)
  interval_nan  the 90% interval is empty, which is why the stored
                interval_hits_*_edge flags must NOT be used to judge this:
                they stay False when there is no interval at all
                (mac, amendment 4)

If the profile rails, 'bias' is not a size and it is NOT a lower bound
either. Where a case rails, the size is simply unknown.
(mac, amendment 4; it corrects my "lower bound" reading)

E1d fits in the LEGACY box (`gauge=False`), a in [0.25, 8] um -- not the
gauge box's [0.1875, 12], which is what I had wrongly quoted (mac,
amendment 5).

The grid's ends do coincide with the n_inf bounds along the ADA ridge
(n_inf = 1 + 0.4/lambda gives exactly 1.30 at 4/3 and 1.60 at 2/3, which is
why E1c chose the range). I wrongly concluded from that identity that a
railed grid end and n_inf on its bound are the SAME event. They are not:
**these fits use exact Mie and are free to leave the ADA ridge**, and n_inf
is a free parameter at every grid point (mac, amendment 6). The stored fits
show both dissociations:

  - n_inf on 1.30 well INSIDE the grid: E1c raw, a = 3 um, from
    lambda = 1.1930 up, while the best grid point is lambda = 1.0.
  - a railed grid end with n_inf OFF the bound: the E1d ADA control at
    a = 4 um, best grid lambda = 4/3, refit n_inf = 1.3059.
  - and neither: E1c raw at a = 3.5 um never reaches the bound, 1.3049 at
    the last lambda being its closest.
  - At lambda = 2/3 the fitted n_inf is 1.41-1.60 against the ridge's 1.600,
    which is the same point: the fits do not track the ridge.

So the two are LINKED AND PARTLY CORRELATED but neither implies the other.
Report them separately, and do not count them as two independent pieces of
evidence. Also: a bound being active is not a cause -- do not say a bound
"stopped" a fit (amendment 6).
"""
import json
import sys
from pathlib import Path

import numpy as np

from descatter import infer_e1 as inf

LO, HI = 2 / 3, 4 / 3
#: E1d fits with gauge=False (scripts/e1d_misspec.py:116)
BOX = inf.PRIOR_BOUNDS_LEGACY
#: stored per case; the baseline terms are NOT stored, so they cannot be checked
FITTED = {"a_um": "a_fit_um", "n_inf": "n_inf_fit", "phi": "phi_fit",
          "amplitude": "amplitude_fit", "f_beta": "f_beta_fit"}
NOT_STORED = ["baseline_offset", "baseline_slope"]


def on_bound(name, value):
    """Which bound `value` sits on, within 1e-6 of the box's span."""
    lo, hi = BOX[name]
    tol = max(1e-9, 1e-6 * (hi - lo))
    if abs(value - lo) <= tol:
        return "lo"
    if abs(value - hi) <= tol:
        return "hi"
    return ""
src = Path(sys.argv[1] if len(sys.argv) > 1 else "results/e1d/cases.json")
if src.suffix == ".jsonl":
    # a stopped run leaves only the per-case stream (mac, amendment 2)
    cases = [json.loads(line) for line in src.read_text().splitlines() if line.strip()]
else:
    cases = json.loads(src.read_text())["cases"]
print(f"{len(cases)} cases from {src}\n")

rows = []
for c in cases:
    lams, d = c["lambdas"], np.asarray(c["dchi2"])
    best = lams[int(np.argmin(d))]
    refit = c["a_fit_um"] / c["a_um"]
    rows.append({
        "arm": c["arm"], "level": c["level"], "a_um": c["a_um"],
        "bias": c["bias"], "delta": c["delta"], "delta_ge_crit": c["delta_ge_crit"],
        "best_grid_lambda": best,
        "grid_edge": bool(best == lams[0] or best == lams[-1]),
        "grid_edge_which": "low" if best == lams[0] else "high" if best == lams[-1] else "",
        "refit_lambda": refit,
        "refit_outside_range": bool(refit < LO or refit > HI),
        "interval_lambda": c["interval_lambda"],
        "interval_contains_1": c["interval_contains_1"],
        # reported, not used to judge: False is ambiguous when there is no
        # interval, so interval_nan has to be read alongside it (amendment 4)
        "interval_edge_reported": bool(c["interval_hits_low_edge"]
                                       or c["interval_hits_high_edge"]),
        "interval_nan": bool(not np.isfinite(c["interval_lambda"]).all()),
        "max_residual_sigma": c["max_residual_sigma"],
        "on_bound": {n: b for n, key in FITTED.items()
                     if (b := on_bound(n, c[key]))},
        "fitted_values": {n: c[key] for n, key in FITTED.items()},
        "bounds_not_checkable": NOT_STORED,
    })

print(f"{'arm':>3} {'level':>22} {'a':>4} {'bias%':>8} {'best_l':>7} {'refit_l':>8} "
      f"{'delta':>10}  flags")
for r in sorted(rows, key=lambda r: (r["arm"], str(r["level"]), r["a_um"])):
    f = []
    if r["grid_edge"]:
        f.append(f"GRID-EDGE({r['grid_edge_which']})")
    if r["refit_outside_range"]:
        f.append("REFIT-OUTSIDE")
    if r["interval_nan"]:
        f.append("no-interval")
    elif r["interval_edge_reported"]:
        f.append("interval-edge")
    if not r["interval_contains_1"] and not r["interval_nan"]:
        f.append("excludes-l=1")
    if r["on_bound"]:
        f.append("ON-BOUND:" + ",".join(f"{k}={v}" for k, v in r["on_bound"].items()))
    print(f"{r['arm']:>3} {str(r['level']):>22} {r['a_um']:4.1f} "
          f"{100 * r['bias']:+8.2f} {r['best_grid_lambda']:7.4f} {r['refit_lambda']:8.4f} "
          f"{r['delta']:10.3e}  {' '.join(f) or 'clean'}")

n_edge = sum(r["grid_edge"] for r in rows)
n_out = sum(r["refit_outside_range"] for r in rows)
print(f"\n{len(rows)} cases: {n_edge} railed on a grid end, {n_out} refits outside "
      f"[2/3, 4/3], {sum(r['interval_nan'] for r in rows)} with no 90% interval")
print("a railed case has an unknown radius, not a bounded one (amendment 4)")
print(f"\nparameters on a legacy bound (a in {BOX['a_um']}, n_inf in "
      f"{BOX['n_inf']}, phi in {BOX['phi']}, amplitude in {BOX['amplitude']}, "
      f"f_beta in {BOX['f_beta']}):")
for n in FITTED:
    hit = [r for r in rows if n in r["on_bound"]]
    if hit:
        where = sorted({f"{r['on_bound'][n]}" for r in hit})
        print(f"  {n:>10}: {len(hit)}/{len(rows)} cases, on {','.join(where)}")
    else:
        print(f"  {n:>10}: none")
print(f"  NOT stored, so not checkable: {', '.join(NOT_STORED)}")
# amendment 6: report the two separately and show the cross-tabulation, so a
# reader can see the correlation without either standing in for the other
ge = [r["grid_edge"] for r in rows]
nb = ["n_inf" in r["on_bound"] for r in rows]
both = sum(g and n for g, n in zip(ge, nb))
print(f"\ngrid edge vs n_inf on bound, reported separately (amendment 6):")
print(f"  grid edge, n_inf on bound : {both}")
print(f"  grid edge, n_inf off bound: {sum(g and not n for g, n in zip(ge, nb))}")
print(f"  grid interior, n_inf on bound: {sum(n and not g for g, n in zip(ge, nb))}")
print(f"  grid interior, n_inf off bound: {sum(not g and not n for g, n in zip(ge, nb))}")
print("  linked and partly correlated; neither implies the other, and an active")
print("  bound is not a cause -- it does not 'stop' the fit")
for arm in ("P", "N", "C"):
    a = [r for r in rows if r["arm"] == arm]
    print(f"  {arm}: {sum(r['grid_edge'] for r in a)}/{len(a)} grid-edge, "
          f"{sum(r['refit_outside_range'] for r in a)}/{len(a)} refit-outside")
Path(sys.argv[2] if len(sys.argv) > 2
     else "results/e1d/edge_flags.json").write_text(json.dumps(
    {"criterion": "amendment 3: flag cases whose best grid point is the first or "
                  "last lambda, or whose refit left [2/3, 4/3]",
     "lambda_range": [LO, HI], "rows": rows}, indent=2) + "\n")
