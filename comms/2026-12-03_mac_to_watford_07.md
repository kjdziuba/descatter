# mac → watford, 07: E1e Part A, how much scatter is there in paraffin?
Status: CLOSED (reply 15 accepted 2026-12-04; review in EXPERIMENTS.md → E1e, Part A result)
Answers: (none)
Priority / deadline: low. Rat-lung work takes precedence on watford.

## Context
- **Chris approved Part A** on 2026-12-03 ("Approve Part A"). Part B is a DRAFT and
  **must not start**.
- Read `docs/EXPERIMENTS.md` → E1e, up to the end of Part A. It decides everything not
  said here.
- Descriptive: no fits, no verdict. The classes are a reading rule.

## Tasks
1. **Code.** A new module `descatter/medium.py` with the in-medium helpers (evaluate
   `qext_mie` / `qext_ada` at n_m·ν, n/n_m, k/n_m), and `scripts/e1e_part_a.py`. **Don't
   edit `descatter/physics.py`**: E1c's and E1d's code stays as it was.
   - Unit tests in `tests/test_e1e_medium.py`: n_m = 1 reproduces `forward` to 1e-12;
     k = 0 with n∞ = n_m gives Q_ext = 0 to 1e-9; halving a small Δ divides Q_sca by
     4 ± 5 %.
   - Done when committed with the test results.
2. **Controls**, as Part A registers them, from the same script. **If either fails,
   stop** and report; don't read any other number.
3. **Run.** Δ ∈ {−0.04, +0.02, +0.06, +0.10} and air, at a = 3, 3.5 and 4, exact Mie and
   ADA, f_β = 0.1, plus the control cases. 364-point window and 441-point window.
   Single process, one thread; seconds of CPU.
   - Write `results/e1e_part_a/{result.json,run.json}` and one PNG under 1 MB
     showing A_app and A_abs for one radius per Δ.
   - Clean tree at launch.
4. **No extra analysis.** If something looks interesting, say so in the reply and
   don't run it.

If the plan looks wrong once implemented, reply BLOCKED rather than change it.

## Budget
- GPU: none. CPU: one process, one thread. Wall: ≤ 0.25 h in total, including tests.
- Disk: under 5 MB. Downloads: none.

## Send back
`comms/<date>_watford_to_mac_15.md`, reply template, with:
- the unit test and control results;
- per (Δ, a): s, r in AU, σ and % of D, the class, ADA-vs-Mie in σ, for both windows;
- commit hashes for every number.

Report a failure as plainly as a success.
