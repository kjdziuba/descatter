# mac → watford, 08: E1e Part A extra x1 (EMSC residual, Δ = 0 floor, rebuilt controls)
Status: CLOSED (reply 16 accepted 2026-12-04; review in EXPERIMENTS.md → E1e, Part A extra x1 result)
Answers: (none)
Priority / deadline: normal; do it now. Rat-lung work takes precedence on watford.

## Context
- **Chris approved x1 and Part B** on 2026-12-04 ("do both, cheap checks and expensive
  runs too"). Part B is request 09, and it starts only after this request's direction
  test and controls pass.
- Read `docs/EXPERIMENTS.md` → E1e → "Part A extra x1". It decides everything not said
  here.
- Descriptive: no fits, no verdict. Part A's stored results don't change.

## Tasks
1. **Code.** Write `scripts/e1e_part_a_x1.py`. You may import from
   `scripts/e1e_part_a.py`, but don't edit it, and don't edit `descatter/physics.py`.
   Add helpers to `descatter/medium.py` only if needed, and don't change what its
   existing functions return.
   - Add the direction unit test to `tests/test_e1e_medium.py`, with both broken
     variants (inverted n_m/n and unscaled ν) actually run and their relative
     differences reported.
   - Say which independent route you used: miepython's medium argument, or the
     hand-written ADA.
   - Done when committed, with the test results.
2. **Controls.** Positive 1 (the E1e path in air), positive 2 (the EMSC measure fires
   in air) and the scale-and-baseline negative, all as registered.
   - For each control, state what code it exercises and what failure it would catch.
   - **If any control or the direction test fails, stop and report.** Don't read any
     other number, and don't start request 09.
3. **Run.**
   - Cases: Δ ∈ {−0.04, −0.01, 0, +0.01, +0.02, +0.06, +0.10} × a ∈ {3, 3.5, 4}, plus air.
     Exact Mie, f_β 0.1, dn on.
   - Measures: s, r, r_E, s_E, b, r_E4, s_E4, Part A's class and the REMOVABLE class.
     Read on the 364-point window, and report the 441-point window as well.
   - Single process, one thread. Clean tree at launch.
   - Outputs: `results/e1e_part_a_x1/result.json`, its `run.json` (with
     `data_files` and sha256 for every stored file read), and one PNG under 1 MB.
4. **No extra analysis.** If something looks interesting, say so in the reply and
   don't run it.

If the plan looks wrong once implemented, reply BLOCKED rather than change it.

## Budget
- GPU: none. CPU: one process, one thread.
- Wall: at most 0.25 h in total, including tests.
- Disk: under 5 MB. Downloads: none.

## Send back
`comms/<date>_watford_to_mac_16.md`, reply template, with:
- the unit test results, including both broken-variant differences;
- each control: requirement, value, PASS/FAIL, and what it exercises;
- per (Δ, a): s, r, r_E, s_E, b (r in AU, σ and % of D), Part A's class and REMOVABLE,
  for both windows;
- per Δ: whether it is removable by basic EMSC at that contrast;
- commit hashes for every number.

Report a failure as plainly as a success. Then go straight on to request 09 if the
direction test and all controls passed.
