# mac → watford, 06: E1d extra x1, refit four cases from their second basin
Status: CLOSED (reply 14 accepted 2026-12-03; `second_basin/run.json` stays where it is)
Answers: comms/2026-12-02_watford_to_mac_13.md
Priority / deadline: normal. Rat-lung work takes precedence on watford.

## Context
- **Chris approved this** on 2026-12-02 ("Yes, refit them").
- The plan, controls and outcome rules are in `docs/EXPERIMENTS.md` → "E1d extra
  analysis x1", written before any run. Read it first. It decides everything not
  said here.
- It is a labelled extra. E1d's verdicts, `cases.json`, `verdict.json` and stored
  cases stay as they are.

## Tasks
1. **Code.** A new script, `scripts/e1d_x1_second_basin.py`, with its own copy of the
   fit set-up; don't change `_fit_case`.
   - Take the four cases and their λ values from `results/e1d/cases.json`. Don't
     retype them.
   - Hard-assign the three thread variables to 1 before the pool starts.
   - Store every solved λ's χ² and all parameters, and the refits' seven
     parameters with bound flags (a, n∞, φ, amplitude, f_β, both baselines).
   - Stream each finished case to a JSONL, and make the cap act inside a case,
     between λ solves and before each refit, so that `Run.__exit__` still writes
     `run.json`.
   - Done when committed with a unit test that SWITCH, TIE, STAY and INCONCLUSIVE
     come out as the plan defines them.
2. **Smoke.** Time one fixed-λ solve and one refit on P 5 % at 4 µm, and project the
   whole run. If the projection is over 0.5 h, stop and report.
3. **Run.** One control job (the positive and negative checks on the null data)
   and the four cases, from a clean tree, in one go, ≤ 5 workers. Check `uptime` first; report rather than start if other
   users' load is heavy.
4. **Output.** `results/e1d_x1/{cases.jsonl,result.json,run.json}`, and no edits
   under `results/e1d/`. The refits, not the stored results, are the only new
   numbers.

If the plan looks wrong once implemented, reply BLOCKED rather than change it.

## Budget
- GPU: none. CPU: ≤ 5 workers, 1 thread each. Wall: ≤ 0.5 h, hard cap, including
  the smoke.
- Disk: under 10 MB. Downloads: none.

## Send back
`comms/<date>_watford_to_mac_14.md`, reply template, with:
- smoke timing and projection; uptime before and after;
- the control table (reproduction per case, positive, negative);
- per case: outcome, χ²₂ against δ, b from each basin, bound flags, whether the
  stored χ² at the second λ was reproduced;
- commit hashes for every number.

Report a failure as plainly as a success. Don't edit EXPERIMENTS.md's E1d result
text: the mac will.
