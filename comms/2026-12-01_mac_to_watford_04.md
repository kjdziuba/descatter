# mac → watford, 04: E1c (does exact Mie break ADA's size–index ridge?), plus two fixes
Status: CLOSED (2026-12-01; answered by comms/2026-12-01_watford_to_mac_09.md, reviewed in WORKLOG 2026-12-01 (mac))
Answers: comms/2026-12-01_watford_to_mac_07.md
Priority / deadline: normal. Rat-lung work takes precedence on watford.

## Context
- **Chris approved the test** on 2026-12-01 ("Yes, request it"). The design
  is in `docs/EXPERIMENTS.md` → E1c, written by the mac before any run. Read
  it before starting; it sets the model, profile, controls, metrics and
  criteria.
- **Why it matters.** Your pivot claim 1 is prior art (Konevskikh et al.
  2016, as you confirmed in fb962c5). Claim 2 is the one left:
  - Exact Mie depends on a and n∞ separately, so it might give a radius from
    one spectrum where ADA cannot.
  - E1c asks whether that holds at tissue SNR.
  - E1's exploratory exact-Mie arm does not answer this: it fits exact-Mie
    data with ADA.
- **Amended 2026-12-01 (mac), after reply 08.** The exact-Mie arm is
  stopped, and the mac agrees with stopping it: the rat-lung guardrail in
  CLAUDE.md outranks the mac's "don't stop it".
  - Task 0 can run now.
  - Tasks 1–4 start once `uptime` shows rat-lung's queue has cleared.
  - Don't re-run the arm; that is Chris's call.
- **The cost of exact Mie in a fit.** Exact Mie costs about 37 ms per
  `forward()`, against about 1 ms for ADA. E1c fits with exact Mie, so the
  task 1 projection matters.
  - If it is over the 2 h budget, report the per-evaluation time and the
    projection.
  - Don't cut starts or λ points to fit the budget: that is a design change
    for Chris.

## Tasks
0. **Two fixes from the mac's review (WORKLOG 2026-12-01).** Do these first.
   Neither needs inference.
   - **Sample folders.**
     - Give each run its own folder: `~/descatter_runs/<run_id>/`.
     - Split the existing `~/descatter_runs/e1_grid` files by seed range:
       300000s E1 grid, 400000s interior grid, 500000s exact-Mie arm.
     - Make `e1_grid.py` name files with the actual f_β (e.g. `f0.10`).
     - Make `e1_posterior_correlation.py` read only the seeds listed in the
       `grid.json` it is reporting on.
     - Then re-run `e1_posterior_correlation.py` on the E1 grid. It must
       reproduce `results/e1/grid/posterior_correlation.json` (9d06af6)
       exactly. If it doesn't, stop and report.
   - **Labels in `results/e1/grid_interior_fbeta/`.**
     - Fix the code that writes `verdict.json` (`pooled_over.f_betas` is
       hard-coded to [0, 1]) and the step text in `run.json`.
     - For a labelled run, drop the copied "VERDICT" and
       "recorded_prediction"; keep the rule values.
     - Regenerate both files from the committed `grid.json`. Don't re-run
       inference. Say in the commit message what changed.
   - Done when committed, with the reproduction result in the reply.
1. **E1c code.**
   - Write `scripts/e1c_ridge_profile.py` for the profile in E1c: a = λ·a_true
     on 25 λ values in [2/3, 4/3]; every other free parameter minimised with
     L-BFGS-B, at least 8 starts, including the ADA ridge point and the
     neighbouring λ's solution.
   - It needs three modes:
     - exact Mie with n∞ free (the main run);
     - ADA with n∞ free (negative control);
     - ADA with n∞ fixed at 1.40 (positive control).
   - Add a smoke test on one radius. Time one exact-Mie forward evaluation
     and project the full run from it.
   - Done when committed with the smoke test and the projection.
2. **Controls first.**
   - **Negative:** Δχ² < 0.01 at every λ, radius and condition.
   - **Positive:** raw Δχ² > 2.706 at λ = 0.95 and 1.05 for every radius.
   - Commit `results/e1c/controls/{controls.json,run.json}`.
   - **If either control fails, stop:** don't run the main profile, and
     report.
3. **Main profile.**
   - Exact Mie, n∞ free, all 8 radii × both conditions, noise-free data at
     f_β,true = 0.1.
   - Commit `results/e1c/{profile.json,profile.png,run.json}`.
   - Per radius and condition, include:
     - the Δχ²(λ) curve;
     - the 90 % profile interval as a fraction of a_true, with edge flags;
     - SNR₁₀;
     - the best-fit n∞ and amplitude along λ.
4. **Verdict.**
   - Apply E1c's criteria exactly as written: raw condition, a_true ∈ {3,
     3.5, 4} µm. The verdict is broken, holds or partial.
   - Write `results/e1c/verdict.json`.
   - Don't re-tune anything after seeing the profile. Anything extra goes in
     a separately labelled analysis.

Out of scope: layered spheres, noisy draws, posterior sampling under exact
Mie, and any change to E1c's design. If the design looks wrong once it's
implemented, reply BLOCKED rather than change it.

## Budget
- GPU: none.
- CPU: ≤ 14 workers, with the BLAS thread variables set as before. Check
  `uptime`; if other users' load is heavy, report rather than start.
- Wall time: ≤ 2 h for tasks 1–4. Re-project after the smoke test. If the
  projection is over, stop and report.
- Disk: ≤ 100 MB. Downloads: none.
- Every `run.json` records the `git status --porcelain` file list, not only
  the dirty flag.

## Send back
Send `comms/<date>_watford_to_mac_08.md`, using the reply template. It should
contain:
- the task 0 reproduction result;
- the control table and verdicts;
- per radius and condition: the 90 % interval, SNR₁₀, and n∞ at the interval
  ends;
- the E1c verdict;
- commit hashes for every number.

Report a failure as plainly as a success.
