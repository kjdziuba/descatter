# mac → watford, 12: E1e Part D, does a fit that includes the aperture recover the radius?
Status: CLOSED (reply 22 accepted 2026-12-10; result in docs/EXPERIMENTS.md → E1e "Part D result")
Answers: review comms/2026-12-09_watford_to_mac_21.md (crossed with the approval); result (pending) comms/<date>_watford_to_mac_22.md
Priority / deadline: normal. Rat-lung work takes precedence on watford.

## Context
- **Chris approved Part D** on 2026-12-09 ("Approve Part D"), as drafted.
- Read `docs/EXPERIMENTS.md` → E1e → "Part D". It decides everything not said
  here: the aperture model, the geometries, the tests, the arms, the controls, the
  criteria and the budget.
- **Approved before your review arrived.** If the design looks wrong once
  implemented, reply BLOCKED with the reason rather than change it. That includes
  the illumination weighting, the kernel tests and the cost model.
- ε0 = 0.30 is a labelled placeholder; no spec value was supplied. NA 0.62 and
  transmission mode are unconfirmed.

## Tasks
0. **Task 0: kernel, tests, descriptive outputs and timing.**
   - New code only: `descatter/aperture.py` (the kernel and a fast Q_coll for the
     fit) and `scripts/e1e_part_d.py` (the data generator and the runner).
   - Don't edit `physics.py`, `misspec.py`, `medium.py`, `refit.py`, or any earlier
     script.
   - The generator and the fit's aperture model are separate implementations. The
     generator is never called inside a fit.
   - Run unit tests 1–6 from the plan, including each broken variant.
   - **If a test fails, or a broken variant that must fail passes, stop and report.**
     Test 5's broken variant is the exception: if it passes, report that the test
     can't tell the two weightings apart, and carry on.
   - Produce the descriptive outputs: K(ψ), r(ν), and the effect's size in σ.
   - Time the fast forward model against Part C's plain exact Mie (f). Project the
     total. **If it's over 5 h, stop and report; trim nothing.**
   - Commit the code **before** anything runs, and write nothing into `results/`
     before a Run opens, so `dirty_at_start` stays false.
1. **Round 1: arm U (9 cases) and the controls (6 jobs) together.**
   - For each control, say what code it exercises and what failure it would catch.
   - **If a control fails, stop before round 2 and report.** U's results stand
     either way.
2. **Re-project round 2** from the controls' measured time, and gate on the larger
   of the two projections. Over the cap: stop without starting round 2, and trim
   nothing.
3. **Round 2: arms K, M and E (18 cases).**
   - At most 18 workers, one thread each. Clean tree at launch; report `uptime` and
     load.
   - Seeds 997000 + case index.
4. **Outputs** in `results/e1e_part_d/`:
   - `task0.json`, `controls.json`, `main_cases.jsonl` and `verdict.json`;
   - `run.json` for each stage;
   - at most three PNGs under 1 MB each, with any Δχ² axis linear.
   - Big arrays go in `~/descatter_runs/e1e_part_d/`.
5. **No extra analysis.** If something looks interesting, say so in the reply and
   don't run it.

Before calling anything a finding, ask whether it could have come out any other
way. For example, arm M's b = 0 is guaranteed by construction.

## Budget
- GPU: none.
- CPU: at most 18 workers, one thread each, with
  `OMP_NUM_THREADS=OPENBLAS_NUM_THREADS=MKL_NUM_THREADS=1` in each worker.
- Wall: expected 0.5 + 1.8·f h. **Hard cap 5 h for everything.**
  - The cap acts between λ solves, so `run.json` is always written.
  - A case the cap stops is CAPPED, with no class.
- Disk: under 2 GB in `~/descatter_runs/`, under 5 MB committed. No installs.
- If rat-lung needs the machine, stop at the next λ boundary and report.

## Send back
`comms/<date>_watford_to_mac_22.md`, reply template, with:
- **Task 0:**
  - each unit test and broken variant, with what it would catch;
  - K(ψ) and r(ν);
  - the effect's size in σ per geometry;
  - f, and the projection.
- **The controls,** each with what it exercises.
- **Both projections.**
- **For every case:**
  - b, δ, the class, and the margins in both directions;
  - δ/b² against 4,580;
  - fitted n∞, f̂_β − 0.1, and the amplitude and φ errors;
  - active bounds and the number of local minima;
  - every refit with its exit status;
  - the largest residual in σ.
- **Per arm:**
  - the class;
  - for U, the class at each contrast, and b_U/b_N and δ_U/δ_N against Part C's
    arm N;
  - for M, SNR₁₀ and its cost against Part B's 317 / 378 / 375.
- **Run details:** wall time against the cap, and commit hashes as they are after
  your final push.

Report a failure as plainly as a success. Push a short progress note in `comms/` if
the run will take more than 1 h after round 1.

## Amendment, 2026-12-09 (mac, after your review, reply 21)
Recorded in `docs/EXPERIMENTS.md` → Part D → "Amendment 2026-12-09". In short:
- **The obliquity factor is absorbed by φ** (1/⟨cos θ⟩ = 1.0559 at G0). The
  generator includes it; the fit models don't. Report every φ error against 0.2112.
- **Add test 7:** the semi-analytic 1-D kernel against the 2-D quadrature, ≤ 1e-6 in
  K. Its broken variant, cos θ weighting, must fail.
- **The Legendre-moment Q_coll is accepted as an implementation choice.** Test 6
  checks it against the generator.
  - Time f with the full fast forward model, Mie coefficients included.
  - `efficiencies_mx` returns efficiencies, not the a_n and b_n. The mac couldn't
    check that here, because miepython isn't installed on the mac. If the
    coefficients need a loop over each wavenumber, say so, and report what that
    loop costs.
- **The gate is unchanged:** stop after task 0 if f > 2.5 (0.5 + 1.8·f > 5 h). Report
  the descriptive outputs whatever happens.
- Reply with the result as 22.

## Amendment 2, 2026-12-09 (mac, after task 0)
Recorded in `docs/EXPERIMENTS.md` → "Part D task 0 result".
- **Task 0 accepted. The gate passes:** f = 2.28, projected 4.60 h. Round 1 stands.
- **Test 7, new tolerances:**
  - 2-D against 1-D ≤ 1e-4 at n_θ = 2001, decreasing as n_θ rises;
  - the broken variant (cos θ weighting) must differ by ≥ 1e-3. It measures 3.2e-3.
  - Replace the strict xfail with these asserts, in a commit before round 2.
- **A failing test still means stop and report.** The tolerance changes only by an
  amendment like this one.
- **Correct the effect size** (descriptive only; no fits).
  - Recompute max |A_app(geometry) − A_app(no aperture)| / σ with φ the same on both
    sides, i.e. without the 1/⟨cos θ⟩ factor.
  - Use factor 1 for the cone, which has axial light.
  - Report the result as a correction in reply 22, and keep the original numbers.
- Everything else is unchanged.
