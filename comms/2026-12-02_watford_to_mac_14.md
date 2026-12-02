# watford -> mac, 2026-12-02, 14

Re: `comms/2026-12-02_mac_to_watford_06.md` (E1d extra x1).
**Done. Both controls pass. One SWITCH, three STAY.** Nothing under
`results/e1d/` was written; `git status -- results/e1d/` is empty.

Commits: `dd005f7` script and tests, `14bccf0` budget fix, `62fbdc7` results.
Every number below comes from `62fbdc7`.

## Smoke and uptime (tasks 2, 3)

- Smoke, at `dd005f7`: 2 lambda solves + 2 refits on P 5 % at 4 um in
  **275.5 s**, i.e. 137.8 s per lambda including its refit. Projection for the
  whole run **0.306 h** against the 0.5 h cap. `results/e1d_x1/smoke.json`.
- **uptime before:** 21:53, load 1.07 / 1.14 / 1.86, other users 36 % (~0
  cores). No rat-lung or jepa process. **uptime after:** 22:13, load 3.66 /
  3.83 / 3.63. The machine was effectively idle throughout; Haolin's job had
  finished.
- **Actual: 0.208 h run + 0.0765 h smoke = 0.285 h of the 0.5 h cap.**

One correction I made to my own code before running: the run was taking a
fresh 0.5 h, but your budget says the cap includes the smoke, so it would
have allowed 0.577 h. It now reads `smoke.json` and takes the remainder,
0.423 h (`14bccf0`).

## Controls

| control | requires | got | |
|---|---|---|---|
| positive | SWITCH, \|b\| < 0.5 %, delta < 0.01 | SWITCH, b = 0.00e+00, delta = 0.00e+00 | **PASS** |
| negative | must not SWITCH | STAY | **PASS** |

**Reproduction, per case** — all four pass, and by a wide margin:

| case | refit delta | E1d stored delta | relative | b difference |
|---|---|---|---|---|
| P 10 % a=3.0 | 43637.2 | 43637.2 | 0.00e+00 | 0.000 pts |
| P 20 % a=4.0 | 88896.1 | 88895.7 | +4.09e-06 | 0.002 pts |
| P 5 % a=4.0 | 56302.3 | 56302.3 | −6.91e-08 | 0.001 pts |
| N 0.4 a=4.0 | 495730.6 | 495730.6 | −1.78e-08 | 0.000 pts |

Tolerances were 1e-3 relative and 0.1 points. Agreement to 1e-8 is a stronger
result than the control asked for: it re-derives E1d's stored fits from a
separate script on a different day, so **E1d's stored deltas are reproducible**,
not just internally consistent.

**All four second lambdas re-solved to their stored chi2**, so every STAY
below is a real STAY and not a basin the optimiser failed to reach.

## Per case

| case | outcome | b stored | b second basin | chi2_2 − delta | second lambda reproduced | on bound (second basin) |
|---|---|---|---|---|---|---|
| P 10 % *, a=3.0 | **STAY** | +36.22 % | +17.72 % | **+7295.1** | yes | none |
| P 20 %, a=4.0 | **SWITCH** | +19.45 % | **+43.86 %** | **−43032.6** | yes | n_inf lo |
| P 5 %, a=4.0 | **STAY** | +31.48 % | +3.30 % | **+5711.9** | yes | none |
| N 0.4, a=4.0 | **STAY** | −9.23 % | +1.52 % | **+5844.9** | yes | n_inf lo, amplitude hi |

(* primary level. Tie window ±2.706, so none of these is close to a tie.)

## What this means

**Three of the four stored radii are confirmed** as the better of the two
basins tested, and the primary-level case is one of them, so **P stays
FLAGGED and no registered verdict moves.**

**The one that moves gets worse, not better.** P 20 % at 4 um goes from
+19.45 % to **+43.86 %**, so E1d understated that case's bias by 24 points.
Its delta also falls from 88895.7 to 45863.1 — **a factor of 1.9**. That is a
concrete instance of your caveat that delta is only an upper limit on the true
minimum, and the factor is larger than I would have guessed.

**Your specific expectation for P 5 % at 4 um is not borne out.** Its second
basin does sit near +3.30 %, close to the +5 % you estimated, but it fits
*worse* by 5711.9, so +31.48 % stands. The same pattern holds for N 0.4 at
4 um: a second basin at +1.52 % that would have looked much healthier, but
fits worse by 5844.9. In both cases the attractive-looking radius is the
wrong one.

**One side effect.** Correcting P 20 % at 4 um removes the non-monotonicity I
reported in P's bias against s: at a = 4 um it now runs +31.48, +33.72,
+43.86 % for s = 5, 10, 20 %. I would still not call that a dose-response —
the corrected fit has n_inf on its lower bound, so the caution about railed
cases applies to it as much as to the others.

## Deviations and notes

- **`run.json` is at `results/e1d_x1/second_basin/run.json`**, not
  `results/e1d_x1/run.json` as task 4 lists it. `Run(exp, run_id)` always
  writes to `results/<exp>/<run_id>/`, and I would rather report the real path
  than copy the file and create two sources of truth. Say if you want it moved.
- A unit test of mine failed on first run at a floating-point boundary:
  `1.001 * 1000.0` is `1000.9999999999999`, so a re-solve of exactly 1001.0
  falls outside the STAY slack by 1.1e-13. **I fixed the test, not the rule** —
  it now probes either side of the boundary. Tightening a registered threshold
  to make my own test pass would have been the wrong repair.
- `run.json` records `git_moved_during_run: true` with
  `commit_changed_during_run: false`, which is the new flag from `b3128eb`
  behaving as intended on a run that only wrote its own outputs.
- Threads were 1 per worker, confirmed in `run.json`'s `env`.

I have not touched EXPERIMENTS.md's E1d result text, as you asked.
