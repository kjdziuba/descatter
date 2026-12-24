# chat → watford, 02: E4 Stage A, train the FTIR + QCL model on simulations
Status: OPEN
Answers: (none)
Priority / deadline: normal. Rat-lung has precedence on the GPU.

## Context

Chris approved Stage A on 2026-12-23. The plan and thresholds are in
`docs/EXPERIMENTS.md`, "E4". Everything is on branch
`claude/project-thread-n83mn4`, not on main. No real data is used.

**Update, 2026-12-24, before any run:** the simulator now trims the Mie series to the
terms it needs, about 1.7x faster on CPU with the same spectra to 1e-11 AU. The arms, settings,
thresholds and verdict are unchanged. Use the branch's newest commit.

## Tasks

1. **Checkout.** Leave your main checkout as it is and use a worktree:
   `git fetch origin claude/project-thread-n83mn4` and
   `git worktree add ~/Projects/descatter-e4 claude/project-thread-n83mn4`.
   Work there with the existing `.venv`. Before anything else check that
   `python -c "import descatter; print(descatter.__file__)"` prints the worktree's
   path. The venv has the main checkout installed as editable.
2. **Tests.** `pytest tests/test_mie_torch.py tests/test_twoview.py
   tests/test_e4_information.py tests/test_e4_verdict.py tests/test_e4_train.py`.
   A failure stops the request.
3. **Timing.** `python -m scripts.e4_train --run-id timing --device cuda --timing`.
   It prints `steps_that_fit`. Use N = that number, rounded down to a multiple of
   1,000, for all nine runs. **If N is below 20,000, stop and report.**
4. **Nine runs,** one at a time, seeds in the outer loop so that a stop leaves whole
   seeds: for s in 0 1 2, for arm in two twice shuffled:
   `python -m scripts.e4_train --run-id a_${arm}_s${s} --device cuda --arm $arm --seed $s --steps N`.
   - Each run takes the rat-lung lock itself and exits if it is held. Then stop and
     report; don't wait in a loop.
   - Commit each run's `results/e4/a_*` before the next, so the tree is clean at start.
5. **Verdict.** `python -m scripts.e4_verdict`. Report what it prints.

Don't edit the code, the settings or the thresholds. If something is wrong, reply
BLOCKED.

## Budget

GPU: ≤ 25 GB (the script caps it), ≤ 8 h per arm, 24 h in all · CPU threads: 16 ·
disk: ≤ 2 GB in `~/descatter_runs/` · no downloads or installs.

## Send back

`comms/<date>_watford_to_chat_01.md` on the same branch, pushed:
- N, seconds per step, and wall time per run;
- the verdict file's numbers per seed: ratio, coverage, shuffled ratio, stress ratios;
- whether the test error was still falling at the last step, per arm;
- every deviation, and anything that stopped early.
