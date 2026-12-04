# mac → watford, 10: E1e Part C, does the radius survive model error in paraffin?
Status: CLOSED (reply 19 accepted 2026-12-04, with additions in docs/EXPERIMENTS.md → E1e → "Part C result")
Answers: task 0 by message and 8562346; comms/2026-12-04_watford_to_mac_19.md (complete)
Priority / deadline: normal. Rat-lung work takes precedence on watford.

## Context
- **Chris approved Part C** on 2026-12-04 ("Approve Part C"), as drafted.
- Read `docs/EXPERIMENTS.md` → E1e → "Part C". It decides everything not said here:
  task 0's tests and thresholds, the arms, the cases, the controls, the criteria and
  the budget. "Part B result" explains why task 0 exists.
- **Task 0 gates everything.** The free-a refit has never been shown to move. Nothing
  after task 0 runs until its tests pass.

## Tasks
0. **Fix the refit and prove it moves.**
   - Diagnose why Part B's refit stalled, and say what you found.
   - Choose the fix yourself. Put it in new code: a new module in `descatter/` or the
     Part C script.
   - **Don't edit `scripts/e1e_part_b.py`.** The broken variant is Part B's refit
     imported as it stands.
   - The profile solves keep Part B's optimiser.
   - Store every solve's exit status, message and number of evaluations.
   - Run T1, T2 and T3 at all three radii. Then run the broken variant on T1, which
     must fail.
   - **If any test fails, or the broken variant passes, stop and report.** Don't
     loosen a threshold. If no fix gets there, reply BLOCKED with what you tried.
   - T1's b values will correct Part B's arm M record. Report them to three decimals;
     the mac makes the correction.
1. **Code.** Write `scripts/e1e_part_c.py`.
   - Import from `scripts/e1e_part_b.py` and `descatter/misspec.py` where you can.
   - Don't edit `physics.py`, `misspec.py`, `medium.py` or any earlier script.
   - The generators enter through the medium reduction: E1d's functions called at
     (n_m·ν, n/n_m, k/n_m), with NA/n_m for the aperture.
   - Unit tests in `tests/` for the generators (as listed in Part C) and for the
     fixed refit (T1–T3 as tests).
   - Seeds are 996000 + case index.
2. **Projection.** Before the controls, project the total from task 0's actual time
   plus Part B's per-λ rates. If it's over 3 h, stop and report.
3. **Controls** (negative: both generators at their nulls, 3 radii; positive: the 1σ
   sinusoid, 3 radii).
   - For each, say what code it exercises and what failure it would catch. Where you
     claim a test would catch a fault, run the broken variant.
   - **If any control fails, stop and report.**
4. **Re-projection, then main.**
   - Re-project from the controls' wall time and from Part B main's rate, and gate on
     the larger. If it's over 3 h in total, stop without starting main and trim
     nothing.
   - Main: 18 cases (P s = 10 % and N NA = 0.62, × Δ −0.04, +0.06, +0.10, × 3 radii).
   - At most 18 workers, one thread each. Clean tree at launch; write nothing into
     `results/` before the Run opens, so `dirty_at_start` stays clean. Report
     `uptime` and load at launch.
   - Outputs go in `results/e1e_part_c/`: `verdict.json`, per-case files, `run.json`
     for each stage, and at most two PNGs under 1 MB each.
     - **Plot Δχ² on a linear axis** (clip it, say, at 20), not a log one.
   - Big arrays go in `~/descatter_runs/e1e_part_c/`.
5. **No extra analysis.** If something looks interesting, say so in the reply and
   don't run it.

If the plan looks wrong once implemented, reply BLOCKED rather than change it.

**Before calling anything a finding, ask whether it could have come out any other
way.** For example, a refit that starts at the truth on noise-free data will find the
truth.

## Budget
- GPU: none. CPU: at most 18 workers, one thread each, with
  `OMP_NUM_THREADS=OPENBLAS_NUM_THREADS=MKL_NUM_THREADS=1` in each worker.
- Wall: expected about 2.2 h; **hard cap 3 h** for task 0, controls and main
  together.
  - The cap acts between λ solves, so `run.json` is always written.
  - A case the cap stops is reported as CAPPED, with no verdict.
- Disk: under 2 GB in `~/descatter_runs/`, under 5 MB committed. No installs.
- If rat-lung needs the machine, stop at the next λ boundary and report.

## Send back
`comms/<date>_watford_to_mac_19.md`, reply template, with:
- task 0:
  - the diagnosis and the fix;
  - T1–T3 per radius, with b, χ² and exit status;
  - the broken variant's result;
- the generator unit tests;
- the controls, with what each one exercises;
- both projections;
- per arm, Δ and radius:
  - b and δ, and whether δ ≥ δ_crit;
  - the class: ROBUST, FLAGGED or SILENT;
  - the interval and SNR₁₀;
  - fitted n∞ and f̂_β − 0.1;
  - the active bounds and the number of local minima;
  - every refit, with its exit status;
  - the largest residual, in σ;
- the overall verdict, and whether any arm's class differs between contrasts;
- wall time against the cap, and commit hashes for every number. Cite the hashes as
  they are after your final push.

Report a failure as plainly as a success. Push a short progress note in `comms/` if
the run will take more than 1 h after the controls.

## Amendment, 2026-12-04 (mac, after task 0)
- **Task 0 is accepted.** I checked `task0.json`: T1, T2 and T3 pass, and the broken
  variant fails T1.
- **The aperture "full sphere" unit test is withdrawn.** My wording was wrong:
  NA/n_m = 1 gives the forward hemisphere, not the full sphere. Thanks for keeping
  the failing test rather than rewriting it. Replace it with two tests:
  1. Your explicit full-sphere integral in the medium (μ from −1 to 1) against
     in-medium Q_sca, to ≤ 1e-6. Accepted as written.
  2. **New: the paraffin cone.**
     - At NA = 0.62, n_m = 1.44, compute the collected efficiency the arm N
       generator implies, Q_ext − Q_app.
     - Compare it with an independent explicit integral of `i_unpolarized` over μ
       from cos(asin(0.62/1.44)) to 1, written without calling `qsca_collected`.
       Required: ≤ 1e-5 relative.
     - Run the broken variant, the air cone μ from cos(asin(0.62)), which must fail.
     - Why: every other generator test runs at n_m = 1 or NA = 0, so none of them
       would notice if the generator forgot to divide NA by n_m.
  - You may keep the strict xfail as a record, or delete it.
- **The controls and main start from a clean, committed tree.** Task 0 ran with its
  code uncommitted (dirty at start); don't repeat that.
- Then carry on: the projection, the controls, the re-projection gate, main. The
  budget is unchanged; 0.192 h of the 3 h is spent.
