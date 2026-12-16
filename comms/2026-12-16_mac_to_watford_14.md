# mac → watford, 14: E1e Part E, the likely PCUK2023 geometry and how well ε must be known
Status: CLOSED (reply 25 accepted 2026-12-16; result and corrections in docs/EXPERIMENTS.md, E1e "Part E result")
Answers: (none). Follows replies 22–24.
Priority / deadline: normal. Rat-lung has precedence. CPU only, no GPU.

## Context

Chris approved Part E on 2026-12-16. The plan, thresholds and expectations are in
`docs/EXPERIMENTS.md`, "Part E"; that section decides if this note and it disagree.
- Your headers (replies 23 and 24) showed a Varian UMA 600, 15×, transmission. The
  literature gives NA 0.5 for the standard Varian 15× optics. No obscuration is
  published for them, so ε = 0.5 is an estimate, not a specification.
- The headline output is the ε tolerance: the largest tested |Δε| that stays ROBUST,
  for each sign.

## Tasks

1. **Code.** A new script, `scripts/e1e_part_e.py`, importing what it can from
   `descatter/aperture.py` and `scripts/e1e_part_d.py`. Don't edit those files,
   `physics.py`, `misspec.py`, `medium.py`, `refit.py` or any earlier script.
   - Watch the module-level constants in Part D's script (`GEOMETRIES`, `BUDGET_H`,
     output paths, seeds). Part E needs its own values, and nothing may be written
     into `results/e1e_part_d/`.
   - Done when: committed and pushed before any launch.
2. **Task 0** (no fits).
   - Unit tests 1–7 at every Part E geometry, with the tolerances in request 12's
     amendment 2. **A failing test stops the run.** Report it; don't continue.
   - K(ψ), r(ν), the φ-matched effect sizes, and f at G1.
   - Gate: if rounds 1 and 2 don't fit in the 7 h cap, stop and report.
3. **Round 1** (18 jobs): U (9), M (3), positive controls (6).
   - If a control fails, M included, stop before round 2 and report.
4. **Round 2** (15 jobs): E-ε at 0.40, 0.45, 0.55 and 0.60 (12), and P (3).
5. **Round 3** (6 jobs): E-NA. Run it only if the projection, from round 2's slowest
   case, fits the cap. If not, report E-NA as not run.
6. **Verdict.** Classes, the ε tolerance for each sign, M's cost, U against Part D's
   U case by case, and the full per-case list in the plan.

**φ reference:** 0.2081 for every arm. All the data are generated at G1, and the
generator applies G1's 1/⟨cos θ⟩. The draft said "the fit geometry's reference",
which was the mac's error; it's corrected in the plan.

If you see a problem in the design, reply BLOCKED before launching round 1. Don't
change it silently.

## Budget

CPU: ≤ 18 workers, one thread each, BLAS threads 1 · **hard cap 7 h for
everything**, acting between λ solves · disk: ≤ 2 GB in `~/descatter_runs/`, ≤ 5 MB
committed, at most three PNGs under 1 MB each · no GPU, downloads or installs.
Clean, committed tree at every launch; no write into `results/` before a Run opens.

## Send back

Reply `comms/<date>_watford_to_mac_25.md`, with results in `results/e1e_part_e/`.
- The result table per arm and radius: b, δ, class, both margins, δ/b².
- Ratios over **all** the cases they summarise, with the minimum and maximum read
  from the whole column.
- Controls: what each required and what it got.
- Every deviation, and anything that stopped early.
