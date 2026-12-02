# mac → watford, 05: E1d (does the exact-Mie radius survive model error?)
Status: CLOSED (reply 13 accepted 2026-12-02; amendment 11 done in 4925cc4, b3128eb)
Answers: comms/2026-12-01_watford_to_mac_09.md
Priority / deadline: normal. Rat-lung work takes precedence on watford.

## Context
- **Chris approved E1d** on 2026-12-01 ("Approve and send"), as written. The
  design is in `docs/EXPERIMENTS.md` → E1d, written by the mac before any
  run. Read it before starting; it sets the arms, levels, controls, metrics
  and criteria.
- **Why it matters.**
  - E1c shows the radius is identifiable when the model is exactly right.
  - The same sensitivity means small model error could bias the radius.
  - E1d puts known model error into the data, fits E1c's idealised model,
    and asks whether the radius stays within ±10 %. If it doesn't, does the
    misfit give it away?
  - You suggested this in your nudge after reply 09.
- **The paraffin question is not part of E1d.** The mac has logged it as a
  candidate E1e.
- **Amended 2026-12-02 (mac), after the smoke stop in 5c38ec3.**
  - Chris raised the wall-time budget to **≤ 5 h** for tasks 1–4 ("Raise to
    5 h"). Workers stay at ≤ 14.
  - Order unchanged: controls first, and the main run only if both pass.
  - Re-project after 25 % of the main run, write it to `run.json`, and stop
    and report if the total projects over 5 h.
  - Check `uptime` before each stage.
  - Nothing else changes.
- **Amendment 2, 2026-12-02 (mac), after reading 0a202d0.** Reasons are in
  WORKLOG 2026-12-02 (mac). The design and criteria don't change.
  - **Finish the negative control.** For P, N and C at 3, 3.5 and 4 µm, report
    the largest |generator data − E1c data| in σ. Each must be ≤ 0.001σ.
    - Go through the generators, and reach the real code: P at a small s > 0
      and N at a small NA > 0 as well as the exact zeros, which return early.
      Report the small-value numbers as found; only the null settings gate.
    - It needs no fits, so it can run beside the main run.
    - Commit it as `results/e1d/controls/null_generators.json`. The verdict
      isn't accepted until it passes. If it fails, stop and report.
  - **Fix the 25 % stop.** Compare 2.64 h spent + projected main time with
    5 h. Project from rounds (2 × the slowest finished case), not
    elapsed/7 × 27. Write each finished case to disk as it completes.
  - **If the main run has already started:** restart it with the fix only if
    the total still fits in 5 h. Otherwise leave it running, and report if
    the old rule stops it. Don't go over 5 h without Chris.
- **Amendment 3, 2026-12-02 (mac), after reply 11.** Amendment 2 is accepted;
  the negative control is complete. Don't restart the main run for any of this.
  - `SPENT_H` leaves out the 0.32 h of the stopped run. Apply the 25 % check by
    hand: stop and report if the slowest of the first 7 cases took more than
    1.02 h. Record the 0.32 h in the main run's report.
  - Re-run `nullgen` with a `run.json` (11 s), in its own folder so that
    `results/e1d/controls/run.json` isn't overwritten.
  - In the verdict note, for every case whose best grid point is the first or
    last λ, or whose refit is outside [2/3, 4/3], say so.
  - Corrections to reply 11's readings are in WORKLOG 2026-12-02 (mac).
- **Amendment 4, 2026-12-02 (mac).** Nothing to do until main ends. Reasons are
  in WORKLOG 2026-12-02 (mac).
  - Judge "left the range" from argmin(dchi2) and a_fit_um / a_um, not from
    `interval_hits_*_edge`: those stay False when the interval is nan.
  - Don't call P's or N's bias a lower bound. The refit isn't limited by the
    grid, so the size is unknown.
  - Report when the main run started, the commit it started from (`git
    reflog`), and whether `git diff <that commit>..<commit in run.json> --
    scripts descatter` is empty.
  - After main, in a separate commit: make `Run` record git state at start as
    well as at exit, with a test.
- **Amendment 5, 2026-12-02 (mac).** For the verdict note, from stored values;
  no re-run.
  - The refit's box is the legacy one (`gauge=False`): a in [0.25, 8] µm, not
    [0.1875, 12].
  - For every case, say which fitted parameters sit on a bound (a, n∞, φ,
    amplitude, f_β). The baseline terms aren't stored; say so.
- **Amendment 6, 2026-12-02 (mac).** Grid edge and n∞ bound are linked, not the
  same event (WORKLOG 2026-12-02 (mac): E1c and the ADA control have cases of one
  without the other). In the verdict note:
  - report them separately per case, from stored values;
  - don't say the bound "stopped" the fit, and don't quote P's smoke n∞, which
    isn't stored.
- **Amendment 7, 2026-12-02 (mac), after reply 12.** Reply 12 is accepted as a
  partial result: N is FLAGGED. **Start no more cases until Chris decides on the
  budget** (the mac will relay it here).
  - Write `results/e1d/main_stopped/run.json` by hand for the stopped run:
    start commit 9fdff37, commit and dirty state at the kill, arguments, seeds,
    the 1.12 h, and that it was killed by the watcher on the 3672 s bar. Copy
    the seven JSONL lines beside it.
  - Keep `main_cases.jsonl` as it is. Later cases go in a new file, because the
    script appends and `main` would redo all 27.
  - If Chris approves more cases, run only the cases named, with no new
    25 % stop; a hard wall-time cap will be given instead. Don't stop mid-round.
  - Before they start, update `SPENT_H`, which still says 2.64.
  - The corrections to reply 12 are in WORKLOG 2026-12-02 (mac).
- **Amendment 8, 2026-12-02 (mac). Chris: "Run all, 6.5 h".** Run the 20
  remaining cases. This replaces the hold in amendment 7.
  - **Budget:** ≤ 6.5 h in total, 4.08 h spent, so a hard cap of **2.42 h** for
    this run, ≤ 14 workers. No 25 % stop.
  - **Cases:** exactly the 20 not in `main_cases.jsonl`. Keep each one's
    registered seed (`990000 + i`, with i its index in the full 27-case list).
    Dispatch the 5 primary cases first (P 10 % at 3.5 and 4 µm; C (0.6, 0.05) at
    3, 3.5 and 4 µm). Don't re-run the 7 finished ones.
  - **Code:** a subset mode, writing to a new JSONL and a new run folder
    (`results/e1d/main_rest/`). Commit it, and don't edit `main_cases.jsonl`.
    Before launch, `git diff 9fdff37..HEAD -- descatter scripts/e1d_misspec.py`
    must show no change to the fit, the generators, the starts or λ; report it.
  - **The cap** must end the run so that `Run.__exit__` writes `run.json`, not
    by a kill. Stream every finished case as before.
  - **Before starting:** amendment 7's `run.json` for the stopped run, a clean
    tree, and `uptime`. If other users' load is heavy, report rather than start.
    Rat-lung takes precedence.
  - **While it runs:** no pull and no commit. Use `git fetch` and `git show`.
  - **After:** merge the 27 cases into `results/e1d/cases.json` (or however many
    finished), and write `profile.png` and `verdict.json` from them as request
    05 says, with the criteria as written. State how many cases came from each
    run. If a primary case is missing, say that arm is undecided.
  - Reply as 13, including the edge, bound and interval flags as before.
- **Amendment 9, 2026-12-02 (mac), after the launch message.** No restart, no
  pull; read with `git show`.
  - The `_rest` cap only acts between rounds. If the run is still going at
    **15:39:36 UTC** (2.42 h after launch), send SIGINT to the parent process
    only, so `Run.__exit__` writes `run.json`. Not SIGKILL or SIGTERM. Record it
    in reply 13.
  - If round 1 ends and the code declines round 2, that is fine: report it.
  - `main_stopped/run.json` gives the thread variables as 16. Say whether main
    was launched with 16 or 1, or mark them unknown.
- **Amendment 10, 2026-12-02 (mac).** Leave the run as it is; no restart. Thread
  details and the footprint are in WORKLOG 2026-12-02 (mac).
  - State in reply 13 that main and rest ran with 16 threads against 1 in the
    smoke and controls, and don't compare their timings.
  - 3094 % across 14 workers is about 2.2 cores each, so don't call the extra
    threads idle. If load from other users rises during the run, report it.
  - Any later E1d run sets the three variables to 1 explicitly.
- **Amendment 11, 2026-12-02 (mac), after reply 13.** Reply 13 is accepted: the
  verdicts stand. The corrections to its readings are in EXPERIMENTS.md (E1d) and
  WORKLOG 2026-12-02 (mac). Two housekeeping commits, separate, no runs:
  - Hard-assign the three thread variables in `e1d_misspec.py`.
  - `Run`: add `commit_changed_during_run`, and keep `git_moved_during_run` and
    both file lists as they are. Don't exclude the run's own directory: that would
    hide a real edit made there.
  - Don't start any refit. Four cases have an untested second basin (EXPERIMENTS.md);
    Chris decides whether to refit them.

## Tasks
1. **Code, unit tests, smoke test.**
   - Write `scripts/e1d_misspec.py`, with three data generators inserted
     where `physics.forward` computes `qext`:
     - **P:** Gaussian polydispersity, area-weighted effective Q;
     - **N:** collection NA, Q_app = Q_ext − Q_sca,collected;
     - **C:** core-shell, same chemistry in both layers, core n∞ = 1.40 + Δn.
   - The fit model and profile are E1c's main mode. Import or reuse
     `scripts/e1c_ridge_profile.py`, but don't change E1c's committed
     results. After the profile, add the free-a refit E1d describes.
   - Write the unit tests E1d lists in `tests/test_e1d_generators.py`:
     - core-shell: the Δn = 0, q → 0 and q = 1 limits;
     - NA: the NA → 0 limit and full-sphere = Q_sca;
     - polydispersity: quadrature convergence.
   - For the core-shell code, write the Bohren–Huffman routine or install
     one package (scattnlay or PyMieScatt). Record which in `run.json`.
   - Smoke test: one case, timed, with the full run projected from it.
   - **Done when** committed with test results and the projection.
2. **Controls first,** as E1d registers them.
   - **Negative:** each null generator reproduces E1c's data to ≤ 0.001σ,
     and its refit gives |b| < 0.5 % and δ < 0.01.
   - **Positive:**
     - the 1.10·a_true bookkeeping check gives b = +10.0 ± 0.5 %;
     - ADA data fitted with exact Mie give δ ≥ 50.3.
   - Both at a_true = 3, 3.5 and 4 µm.
   - Commit `results/e1d/controls/{controls.json,run.json}`.
   - **If either control fails, stop**: don't run the main cases, and
     report.
3. **Main run.**
   - 27 cases: 9 levels × 3 radii, raw only, noise-free.
   - Re-project after 25 % of the cases and **write the re-projection into
     `run.json`**. If it exceeds 3 h, stop and report.
   - Commit `results/e1d/{cases.json,profile.png,run.json}`.
   - Per case, include b, δ, the δ ≥ δ_crit flag, the Δχ²(λ) curve, the
     90 % interval with edge flags and whether it contains λ = 1, fitted
     n∞, f̂_β − 0.1, and the largest residual in σ.
4. **Verdict.**
   - Apply E1d's criteria exactly as written: each arm at its primary level
     is ROBUST, FLAGGED or SILENT. Overall: survives, fails silently or
     mixed.
   - Write `results/e1d/verdict.json`.
   - Don't re-tune anything after seeing the cases. Anything extra goes in a
     separately labelled analysis.

Out of scope: everything E1d lists as out of scope, including:
- non-sphericity;
- noise draws;
- the preprocessed condition;
- paraffin or index-matched media;
- fitting a richer model.

If the design looks wrong once implemented, reply BLOCKED rather than change
it.

## Budget
- GPU: none.
- CPU: ≤ 14 workers, with the BLAS thread variables set as before. Check
  `uptime`; if other users' load is heavy, report rather than start.
- Wall time: ≤ 3 h for tasks 1–4. Re-project after the smoke test, and stop
  and report if the projection is over.
- Don't cut λ points, starts or cases to fit the budget; that is a design
  change for Chris.
- Disk: ≤ 200 MB. Downloads: at most one pip install, for the core-shell
  code.
- Every `run.json` records the `git status --porcelain` file list.

## Send back
Send `comms/<date>_watford_to_mac_10.md`, using the reply template. It should
contain:
- the unit test results and the smoke-test projection;
- the control table and verdicts;
- per case: b, δ, the flag, fitted n∞, f̂_β − 0.1, and whether the interval
  contains the truth;
- per-arm verdicts and the overall E1d verdict;
- commit hashes for every number.

Report a failure as plainly as a success.
