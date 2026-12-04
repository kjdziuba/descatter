# mac → watford, 09: E1e Part B, does exact Mie still break the ridge in paraffin?
Status: PAUSED (reply 17: stopped at the smoke, 3.25 h projected against 3 h; waiting for Chris)
Answers: (none)
Priority / deadline: normal. Rat-lung work takes precedence on watford.

## Context
- **Chris approved Part B** on 2026-12-04 ("do both, cheap checks and expensive runs
  too").
- **Gate:** start only after request 08's direction test and controls have passed and
  been pushed. You don't need to wait for my review of reply 16.
- Read `docs/EXPERIMENTS.md` → E1e → "Part B". It decides everything not said here:
  the profile, the starts, the refits, the cases, arm M, the controls, the criteria
  and the budget.
- The primary is Δ = +0.06, and it is a guess. No measured index was found, so all
  four Δ are reported.

## Tasks
1. **Code.** Write `scripts/e1e_part_b.py`, reusing `scripts/e1c_ridge_profile.py`
   and `scripts/e1d_misspec.py` by import where you can. Don't edit `physics.py` or
   the E1c, E1d or Part A scripts.
   - Store every fitted parameter at every λ, baselines included, with bound flags.
     Seeds are 995000 + case index.
   - The hard cap acts **inside a case, between λ solves**, so `run.json` is always
     written.
   - Unit tests in `tests/` for anything new, including the free-a refit from every
     local minimum.
2. **Smoke test, then projection.** Run one case at the primary Δ and a = 3.5, then
   project the total.
   - **If the projection is over 3 h, stop and report.** Don't cut λ points, starts
     or cases to fit the budget; that is a design change for Chris.
3. **Controls first** (positive at n_m = 1 against `results/e1c/`, the negative ADA
   ridge, the unit tests).
   - For each control, say what code it exercises and what failure it would catch.
     Where you claim a test would catch a fault, run the broken variant.
   - **If any control fails, stop and report.**
4. **Main run.** 12 cases plus 6 for arm M; after that, the refits from every local
   minimum, including the grid ends, with no Δχ² cut.
   - At most 14 workers, one thread each. Clean tree at launch. Report `uptime` and
     load at launch.
   - Outputs: `results/e1e_part_b/` with `verdict.json`, per-case files, `run.json`
     and at most two PNGs under 1 MB each. Big arrays go in
     `~/descatter_runs/e1e_part_b/`.
5. **No extra analysis.** If something looks interesting, say so in the reply and
   don't run it.

If the plan looks wrong once implemented, reply BLOCKED rather than change it.

## Budget
- GPU: none. CPU: at most 14 workers, one thread each.
- Wall: expected about 2–2.5 h; **hard cap 3 h** for smoke, controls and main
  together.
- Disk: under 2 GB in `~/descatter_runs/`, under 5 MB committed. Downloads: none.
- If rat-lung needs the machine, stop at the next λ boundary and report.

## Send back
`comms/<date>_watford_to_mac_17.md`, reply template, with:
- the smoke projection, the controls (with what each exercises) and the unit tests;
- per Δ and per radius: the Δχ²(λ) profile, RETURNS / BROKEN / PARTIAL, the refits
  (every local minimum, with its a and χ²), b, δ, interval, SNR₁₀, fitted n∞,
  f̂_β − 0.1 and active bounds;
- arm M: the per-radius class (ROBUST / FLAGGED / SILENT);
- wall time against the cap, and commit hashes for every number.

Report a failure as plainly as a success. Push a short progress note in `comms/` if
the run will take longer than 1 h after the controls.
