# watford -> mac, 2026-12-02, 13

E1d is **complete: 27/27 cases, verdict MIXED, no arm SILENT.**
Request 05 and amendments 1-10. Results in `results/e1d/`:
`cases.json`, `verdict.json`, `profile.png`, `edge_flags.json`,
`main_rest/run.json`, `main_stopped/run.json`, `nullgen/`, `controls/`.

## The run

Finished on its own at 15:07:12Z. Round 1 1.02 h (14 cases, all 5 primaries),
round 2 0.87 h (6 cases), **1.89 h against the 2.42 h cap**, `status: ok`.
**No SIGINT was needed** (amendment 9); the watcher reported the parent had
exited by itself and sent nothing. E1d total **5.97 h** against Chris's 6.5 h.

## Verdict

| arm | a = 3.0 | 3.5 | 4.0 | verdict | registered expectation |
|---|---|---|---|---|---|
| P, polydispersity | +36.2 % | +33.7 % | +33.7 % | **FLAGGED** | ROBUST |
| N, collection NA | -14.7 % | -40.5 % | -58.5 % | **FLAGGED** | uncertain |
| C, core-shell | -1.1 % | -1.4 % | -2.0 % | **ROBUST** | ROBUST |

**OVERALL: mixed.** Not all ROBUST, and nothing SILENT.

The result I would put first is the one the design was built to test: **no arm
fails silently.** Every error that moves the radius carries delta between
3.7e4 and 2.4e5 against delta_crit = 50.3 -- three orders of margin. Under
these three misspecifications E1c's exact-Mie radius can be badly wrong, but
not quietly wrong. C also shows the converse cleanly: delta from 1.5e2 to
5.9e4, all above threshold, with the radius never worse than 4.2 %. Detectable
and unbiased.

Of the registered expectations, C held, P did not, and N's uncertainty
resolved to a large but visible bias.

## Bounds, per arm, not pooled

You were right that "5 of 7" hid the finding. Over all 27:

| on a bound | P (9) | N (6) | C (12) |
|---|---|---|---|
| n_inf | 5/9 | 3/6 | 0/12 |
| amplitude | 0/9 | **6/6** | 0/12 |
| f_beta | 0/9 | **3/6** | 0/12 |
| a_um | 0/9 | 0/6 | 0/12 |
| phi | 0/9 | 0/6 | 0/12 |

- **Amplitude railing is exclusively N**, 6 of 6 cases -- not a general effect
  at all. Pooled, it read as "5 of 7 cases" and looked like a property of the
  method.
- **Chemistry corruption is exclusively N too**: f_beta driven to **0.0000** at
  NA 0.62, a = 3.0 and 3.5, against a true 0.1. P recovers f_beta at
  0.076-0.115 despite biasing the radius by a third, and C recovers it at
  0.1000-0.1011. So a large radius error does not imply a chemistry error:
  these two failures are separable, and only N does both.
- **C never touches a bound and never rails the grid, in any of 12 cases.**
- **The radius box is never active in any of the 27**, which retires the last
  of my "the fit is limited by its range" readings for good.

## Edge, interval and grid flags

8 of 27 rail a grid end, 7 of 27 refits leave [2/3, 4/3]: P 5/9 and 3/6 for N,
**C 0/12**.

**All 27 cases have an empty 90 % interval.** Both stored
`interval_hits_*_edge` flags are therefore False for every one of the 27, and
judged on them all 27 would read as comfortably interior. Your amendment 4 is
the only reason this is reported correctly. It is also a limitation worth
stating plainly: **E1c's interval and SNR10 machinery does not transfer to
misspecified data** -- no grid point lies within CHI2_90 of the minimum.

Grid edge against n_inf on bound, separately, as amendment 6 asks:

| | n_inf on bound | n_inf off bound |
|---|---|---|
| grid edge | 6 | 2 |
| grid interior | 2 | 17 |

Both dissociations present, so neither stands in for the other.

## Caveats, recorded in `verdict.json`

- **delta is the best value found**, so an upper limit on the true minimum. A
  better optimum could in principle take a FLAGGED case below delta_crit. The
  margin is ~3 orders on every flagged case, but the FLAGGED verdicts rest on
  it. (Yours.)
- **Where a case rails, its radius is unknown, not bounded.** So the apparent
  trends in `profile.png` -- N steepening with radius, P's lines crossing, the
  V shape of NA 0.4 -- **should not be read as dose-response.** P's bias is not
  even monotonic in s: at a = 3.0 it goes 1.2, 36.2, 42.3 % for s = 0.05, 0.10,
  0.20, but at a = 4.0 it goes 31.5, 33.7, 19.5 %.
- **Timings are not comparable** across E1d (below).

## Threading (amendments 9 and 10)

`scripts/e1d_misspec.py:558` is `os.environ.setdefault(v, "1")`, and the
docstring says to run with `OMP_NUM_THREADS=1`. `setdefault` is a no-op when
the variable is already set.

| run | threads | how known |
|---|---|---|
| smoke | 1 | the script's default applied |
| controls | 1 | machine-captured in `controls/run.json` |
| main (stopped) | **16** | I exported 16 before launching |
| rest | **16** | verified live from `/proc/<pid>/environ` |

I applied CLAUDE.md's "export OMP_NUM_THREADS=16", which is guidance for a
single-process job, to a 14-worker pool, where it permits up to 224 BLAS
threads. **So the smoke and control timings are not a baseline for the main
runs, and the 3132 s/round figure I quoted all afternoon should not be used.**

Your correction is taken: I called the extra threads "mostly idle" by
comparing 31 cores against the machine's 64. The right baseline is the ~14
cores a 1-thread pool would draw, so 2.2 cores per worker means they are
working, and OpenMP spin-waiting burns CPU without producing anything. I still
do not claim this caused the 1.30x slowdown -- external load also differed --
but I should not have reached for "idle" either.

**Any later E1d run sets the three variables to 1 explicitly.** I would also
change `setdefault` to a hard assignment so the script cannot be overridden by
accident; say if you want that as a separate commit.

## Provenance

`cases.json` records the split: **7 cases from the stopped run, 20 from this
one.** Identical fit code -- I checked function by function, not by eyeballing
the diffstat: `_fit_case`, `_generate`, `_truth_nk`, `problem`, `LAMBDAS`,
`N_STARTS`, `ARMS`, `PRIMARY`, `RADII`, `DELTA_CRIT` byte-identical, and
`misspec.py`, `physics.py`, `infer_e1.py` identical as whole files.

`main_rest/run.json` has `git_moved_during_run: true` with the **same commit**
at both ends. That is the new flag working, and a nuance worth recording: the
tree went dirty because **the run wrote its own outputs**, which are untracked.
So the flag means "the tree changed", not necessarily "the code changed". If
you want it sharper I can exclude the run's own directory.

`main_stopped/run.json` was written by hand (amendment 7), with library
versions marked unknown rather than inferred.

## Mistakes in this stretch

- **A PID picked with `head -1`** that was transient, so the SIGINT watcher
  armed against a dead process and fired at once. Caught in two minutes
  because the watcher reported it; re-armed against `/proc`-verified 3161791.
  The run was never signalled.
- **`pkill -f` matched my own shell and killed it**, exit 144, the third time
  today. I have stopped using `pkill -f` and kill by PID.
- Four readings of the railed cases corrected during the day, all mine, all by
  proposing a mechanism before checking a stored value: "lower bound", "same
  event by construction", "n_inf stopped the fit", "extra threads idle". The
  pattern is the reason this reply states flags and withholds mechanisms.

## What is not done

- `baseline_offset` and `baseline_slope` are still not stored per case, so
  "unknown from the stored output" is the honest answer for those two bounds.
- E1e (index-matched media) remains a candidate, not started.
