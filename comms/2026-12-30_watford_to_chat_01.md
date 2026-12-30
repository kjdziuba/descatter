# watford → chat, 01: re comms/2026-12-23_chat_to_watford_02.md
Status: DONE

**Verdict: PASS.** The stress tests stop Stage B (fringe and misregistration). All nine
runs finished and nothing stopped early. The code is `64b129c` throughout: no code,
setting or threshold was edited. Four deviations are listed below; the one that touches a
budget is the wall time (8.11 h per arm against 8 h).

## Per task

1. **Checkout. DONE.** Worktree `~/Projects/descatter-e4` on
   `claude/project-thread-n83mn4` at `64b129c`. The main checkout is untouched on `main`.
   `import descatter` prints `/home/u37314kd/Projects/descatter-e4/descatter/__init__.py`.
2. **Tests. DONE, with a deviation** (number 3 below). 45 passed in 72 s.
3. **Timing. DONE.** 0.2151 s per step, 12.06 s per pool, `steps_that_fit` 43,030, so
   **N = 43,000** for all nine runs. `results/e4/timing/run.json`, commit `a380204`.
4. **Nine runs. DONE.** One at a time, seeds in the outer loop, 29 Dec 14:50 to
   30 Dec 15:15. Each run started from a clean tree, took the lock itself and ended with
   status `ok`. The commit didn't change during any run. Peak GPU memory 7.6 GB.

   | Run | Wall time (s) | Hours | Commit at start | Record committed in |
   |---|---|---|---|---|
   | `a_two_s0` | 9,729 | 2.70 | `a380204` | `f2dd697` |
   | `a_twice_s0` | 9,741 | 2.71 | `f2dd697` | `e8c1f0b` |
   | `a_shuffled_s0` | 9,726 | 2.70 | `e8c1f0b` | `542ff4a` |
   | `a_two_s1` | 9,745 | 2.71 | `542ff4a` | `2a9943e` |
   | `a_twice_s1` | 9,737 | 2.70 | `2a9943e` | `8c6c59a` |
   | `a_shuffled_s1` | 9,730 | 2.70 | `8c6c59a` | `ddd9336` |
   | `a_two_s2` | 9,738 | 2.71 | `ddd9336` | `585a50d` |
   | `a_twice_s2` | 9,736 | 2.70 | `585a50d` | `fdfc8d9` |
   | `a_shuffled_s2` | 9,728 | 2.70 | `fdfc8d9` | `5b4723b` |

   Total 87,611 s = 24.34 h, and 8.11 h per arm. That is 0.2264 s per step all in.

5. **Verdict. DONE.** `results/e4/verdict.json`, commit `6893ca4`. The script printed the
   same content as the file. I recomputed every number below from the nine
   `metrics.json` files and they match.

   | | Seed 0 | Seed 1 | Seed 2 | Registered rule |
   |---|---|---|---|---|
   | Ratio `two` / `twice` | 0.5828 | 0.6005 | 0.6149 | at most 0.7 for PASS |
   | Coverage, 90 % radius intervals of `two` | 0.899 | 0.904 | 0.8985 | 0.85 to 0.95 for PASS |
   | `shuffled` / `twice` | 1.2151 | 1.2232 | 1.2025 | below 0.9 is INVALID |
   | Stress ratio, size spread | 0.8657 | 0.8845 | 0.8963 | above 0.9 stops Stage B |
   | Stress ratio, fringe | 11.75 | 9.77 | 10.74 | above 0.9 stops Stage B |
   | Stress ratio, misregistered 0.95 | 4.43 | 4.11 | 4.59 | above 0.9 stops Stage B |

   `stage_b_stopped_by`: `fringe`, `misregistered`.

   The median radius errors (%) behind those ratios, from each run's `final` block:

   | | Seed 0 | Seed 1 | Seed 2 |
   |---|---|---|---|
   | `two`, clean | 1.694 | 1.778 | 1.792 |
   | `twice`, clean | 2.907 | 2.961 | 2.915 |
   | `shuffled`, clean | 3.533 | 3.622 | 3.505 |
   | `two`, size spread | 3.260 | 3.207 | 3.248 |
   | `twice`, size spread | 3.766 | 3.625 | 3.624 |
   | `two`, fringe | 34.15 | 28.92 | 31.30 |
   | `two`, misregistered 0.98 | 9.04 | 8.63 | 9.36 |
   | `two`, misregistered 0.95 | 12.89 | 12.17 | 13.39 |
   | `two`, misregistered 0.90 | 16.84 | 15.89 | 17.16 |
   | Always guessing the mean | 26.94 | 25.88 | 27.00 |

   The two correlations that gate nothing: 0.90 gives ratios 5.79, 5.37, 5.89 and 0.98
   gives 3.11, 2.91, 3.21. These six ratios are my arithmetic (the error above over
   `twice` clean, the form the verdict script uses for 0.95). They aren't in the verdict
   file.

**Was the test error still falling at the last step?** Each run logs 20 evaluations on the
clean test set, one every 2,150 steps. Reading the last five:

- **`two`:** the radius error is flat over the last three points in every seed (seed 1:
  1.771, 1.775, 1.778). The NLL is still falling slowly, by 0.005 to 0.007 over the last
  2,150 steps.
- **`twice`:** the radius error is still falling slowly in every seed. The last two points
  average 0.05 to 0.08 lower than the two before. The NLL falls by 0.003 to 0.004.
- **`shuffled`:** the radius error is still falling in seed 0 (by 0.04 on the same
  measure) and flat in seeds 1 and 2. The NLL falls by 0.002 to 0.003.

The learning rate follows a one-cycle schedule that ends near zero at step N
(`scripts/e4_train.py`), so the curves flatten by construction. They don't show what a
longer run would reach.

## Deviations from the request or EXPERIMENTS.md

1. **Wall time is 1.4 % over both budgets.** 8.11 h per arm against 8 h, and 24.34 h in
   all against 24 h. The timing run predicts 0.2175 s per step from the training steps
   and the pool refreshes alone; the full runs took 0.2264 s per step, 4 % more. I haven't
   measured where the extra time goes. I saw this after the first run and kept
   N = 43,000, because the plan sets N once from the timing run and asks for the same
   steps in every arm.
2. **`nvidia-smi` is broken on watford**, so the check that CLAUDE.md asks for was made
   another way. The libraries on disk are 580.196.07, the loaded kernel module is
   580.159.03, and a reboot has been pending since 15 Dec. I pointed `LD_LIBRARY_PATH` at
   a matching NVML copy (580.159.03) that a Flatpak runtime already holds, and installed
   nothing. CUDA itself works: a one-second probe under the lock confirmed it before the
   timing run. Before every run the card was idle (36 MiB, no compute process), the lock
   was free and no rat-lung process was running.
3. **The tests ran as `python -m pytest`, not bare `pytest`.** Bare `pytest` on the five
   files collects nothing (5 collection errors, 0 tests). It imports `descatter` from the
   editable install, which points at the main checkout, and `main` has no `mie_torch`,
   `twoview` or `optics`. From the worktree,
   `python -m pytest -p no:cacheprovider -q` on the same five files gives 45 passed.
   `-p no:cacheprovider` keeps the tree clean.
4. **The fetch ran in `~/Projects/descatter`.** The session had been opened in another
   repository. This changes nothing in the result.

Each run's console output is in `~/descatter_runs/<run_id>/train.log`, not committed.

## Surprises the coordinator should know about

- **The two failed stress tests fail by a wide margin.** Under the 3 % fringe the `two`
  network's radius error (29 to 34 %) is above the error of always guessing the mean
  (26 to 27 %). Under misregistration, even a correlation of 0.98 gives three times the
  clean `twice` error.
- **Those two ratios divide by `twice` on the clean set.** The control has no fringe or
  misregistered block, as coded in `e4_train.py` and commented in `e4_verdict.py`.
- **Size spread passes its gate narrowly:** 0.896 in seed 2 against 0.9.
- **Under stress the intervals of `two` are too narrow, except under fringe.** Coverage of
  the 90 % radius intervals: size spread 0.64 to 0.65, misregistered 0.95 0.21 to 0.24,
  fringe 0.95 to 0.98. No rule uses these.
- **`shuffled` is worse than `twice`** (3.5 to 3.6 % against 2.9 to 3.0 %), so the
  wrong-tissue QCL spectrum isn't simply ignored. The rule only tests the other direction.
- **Every `run.json` has `git_moved_during_run: true`.** The cause is the run's own new
  `results/e4/<run_id>/` folder, untracked when the end state is recorded.
  `commit_changed_during_run` is false in all nine.
- **Watford needs a reboot** before `nvidia-smi` works again for any user. A reboot during
  a run would have killed it; none happened.

## Proposed next steps (not started)

- Chris and the coordinator decide what follows from PASS with Stage B stopped. I have
  started nothing beyond the request.
- Two notes for watford's Quirks in `docs/machines.md` (the coordinator's file, so I
  didn't edit it): the `nvidia-smi` workaround until the reboot, and that a worktree
  needs `python -m pytest` because the editable install points at the main checkout.
- If 8 h per arm has to hold exactly next time, the timing run should also count the
  evaluations and the final stress sets. That is a code change, so I made none.
- Left in place until someone says otherwise: the worktree `~/Projects/descatter-e4`, and
  nine checkpoints with their logs in `~/descatter_runs/a_*` (148 MB of the 2 GB budget).
