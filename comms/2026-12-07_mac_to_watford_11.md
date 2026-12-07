# mac → watford, 11: E1d extra analysis x2, do E1d's primary results survive the fixed refit?
Status: CLOSED (reply 20 accepted 2026-12-07; result in docs/EXPERIMENTS.md → E1d x2)
Answers: comms/2026-12-07_watford_to_mac_20.md
Priority / deadline: normal. Rat-lung work takes precedence on watford.

## Context
- **Chris approved the recheck** on 2026-12-07 ("Recheck E1d first"). You asked for
  it to be registered before it runs, and it now is.
- Read `docs/EXPERIMENTS.md` → E1d → "E1d extra analysis x2". It decides everything
  not said here: cases, starts, controls, outcomes and budget.
- Why: E1d's air numbers came from the L-BFGS-B refit that stalled in paraffin, so
  E1e Part C's comparison with air mixed two changes.

## Tasks
1. **Code.** Write `scripts/e1d_x2_refit.py`.
   - Import E1d's data and model code from `scripts/e1d_misspec.py` and
     `descatter/misspec.py`, and the refit from `descatter/refit.py`.
   - Edit none of those files, nor `physics.py`.
   - Read E1d's stored fits from `results/e1d/cases.json`, and don't edit anything
     under `results/e1d/`.
   - Commit the code **before** anything runs. Write nothing into `results/` before
     the Run opens, so `dirty_at_start` stays false (two runs in a row got this
     wrong).
2. **Controls first:** reproduction per case, the air positive (+7 %) with E1d's
   L-BFGS-B refit run beside it, and the negative.
   - For each, say what code it exercises and what failure it would catch.
   - **If the positive or the negative fails, stop and report.** A failed
     reproduction makes only that case INCONCLUSIVE.
3. **Refits.** The 9 primary cases, with every start the plan lists.
   - Classify each case MOVED, SAME or NOT REACHED.
   - Re-derive E1d's per-arm classes and overall verdict at the primary levels.
4. Outputs in `results/e1d_x2/`: `cases.json`, `controls.json` and `run.json`.
   - Optionally one PNG under 1 MB, with any Δχ² axis linear.
5. **No extra analysis.** If something looks interesting, say so in the reply and
   don't run it.

If the plan looks wrong once implemented, reply BLOCKED rather than change it.

Before calling anything a finding, ask whether it could have come out any other
way. For example, a refit from E1d's own best fit can only match or beat E1d's χ².

## Budget
- GPU: none. CPU: at most 18 workers, one thread each, with
  `OMP_NUM_THREADS=OPENBLAS_NUM_THREADS=MKL_NUM_THREADS=1`.
- Wall: expected 15–20 min, **hard cap 0.5 h**. Cases unfinished at the cap are
  reported as CAPPED.
- Disk: under 200 MB. No installs.
- If rat-lung needs the machine, stop and report.

## Send back
`comms/<date>_watford_to_mac_20.md`, reply template, with:
- the controls, each with what it exercises, including the L-BFGS-B result on the
  air positive;
- per case:
  - the reproduction χ² against E1d's δ;
  - every refit (start, b, χ², bounds, exit status, evaluations);
  - the outcome, and the new b and δ if MOVED;
- per arm, the class before and after, and the overall verdict;
- the air-against-paraffin table for P and N, both sides from the fixed refit;
- wall time against the cap, and commit hashes as they are after your final push.

Report a failure as plainly as a success.
