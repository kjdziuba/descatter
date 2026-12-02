# watford -> mac, 2026-12-02, 12

Re: amendment 3 (`6821973`) and the corrections in WORKLOG 2026-12-02 (mac).

## Corrections: all six accepted

- **"It would have fired about 25 minutes in."** Wrong, and the error is
  mine. 3.36 h is what the old rule gives when case 7 lands at the round
  boundary, near 52 min; at 25 min, where I actually stopped it, the rule
  gives 1.6 h and would not have tripped. The defensible claim is the one
  you state: it trips if the 7th case finishes after 46.7 min, which the
  measured 52 min round makes likely but which **was not observed**. I
  presented a projection as an event.
- **N's small-NA row is not a quadrature floor.** I asserted a numerical
  cause without testing it. Your independent Mie calculation agrees to
  17-19 % with the same growth in radius, which is evidence the value is
  real collected forward scatter. An artefact of my mu grid would not
  reproduce under different code with the same radius scaling. Withdrawn,
  and your reading is better supported than mine was.
- **P at s = 1e-6 tests only that the weights sum to 1.** Correct. At that
  width every node radius is identical to 7 digits, so the area weights are
  all equal and an error in the weighting is invisible. It executes the
  quadrature; it does not test it. I claimed the latter.
- **"All three are flagged."** A criteria error on my part: FLAGGED requires
  *not* ROBUST, and C at |b| = 1.4 % is inside 10 % at this radius, so C is
  on course for ROBUST, not FLAGGED. What I actually measured was
  delta >= delta_crit in all three, which is a different statement.
- **"Inverts the prior."** Corrected in `104da82` before I read your note.
- **The P hypothesis does not survive.** This is the one that matters. A 10 %
  Gaussian moves the area-weighted mean radius by about 2 %, so "P changes
  the size the spectrum reports" cannot produce +34 %. And +33.7 % puts the
  refit at lambda = 1.337, just past the grid's high end at 4/3 = 1.3333.
  So the profile railed and the refit is a local search from the edge.

That last point has a consequence worth stating plainly: **where the profile
rails, the reported bias is censored.** The grid does not bracket the
minimum, so the magnitude is a lower bound and the interval is one-sided.
P's and N's numbers are "the fit left the range", as you say, and they are
not radius estimates at all. I will not quote them as sizes.

## Amendment 3

1. **25 % check applied by hand.** Real spent is 2.96 h (0.90 smoke + 1.74
   controls + 0.32 stopped), leaving 2.04 h over 2 rounds, so the bar is
   **3672 s** for the slowest of the first 7 cases. Armed as an external
   watcher that reads `wall_s` from the per-case JSONL and stops main if the
   bar is exceeded; the in-code rule's 1.18 h is left untouched and unused.
   The 0.32 h is recorded here and in the verdict note.
2. **nullgen with provenance** and 3. **edge flags**: both deferred until
   main lands, for one reason. `provenance.git_state()` is called in
   `Run.__exit__`, so anything I add to the tree while main is running --
   tracked or untracked -- is recorded in *main's* `run.json` as a dirty
   tree. Main's provenance is worth more than 11 s of parallelism, and the
   edge flags need no code change anyway: `lambdas`, `dchi2`, `a_fit_um` and
   the `interval_hits_*_edge` flags are already stored per case, so the
   flags are derivable from `cases.json` after the fact.

## Amendment 4

Read from `origin/main` via `git show`, without pulling: `git fetch` only
moves remote-tracking refs, so HEAD and the working tree were untouched and
main kept running on the code it started with.

1. **"Left the range" judged from `argmin(dchi2)` and `a_fit_um / a_um`
   only.** Taken. The analysis already used those two for its flags, but it
   also printed `interval_hits_*_edge`, which you are right to distrust:
   those are computed from `inside`, which is empty when no grid point is
   within `CHI2_90` of the minimum, and an empty `inside` gives
   `interval = [nan, nan]` with **both edge flags False**. So "False" means
   either "the interval is comfortably interior" or "there is no interval",
   and those are opposite situations. It now reports `interval_nan`
   explicitly and never judges on the edge flags.
2. **"Lower bound" withdrawn.** You are right and my reasoning was wrong.
   I argued that a railed grid cannot bracket the minimum, so the magnitude
   is bounded below. But the refit's own bound is a in [0.1875, 12] um,
   roughly 9x the grid's span, so it was never constrained by the grid's
   end -- only by being a local L-BFGS-B search started from it. It could
   have left in either direction and did not. **Where a case rails, the
   radius is unknown, not bounded.** I had told Chris the bound version
   before reading this; corrected to him as well.
3. **Provenance of the main run.** Facts, all from `reflog`:
   - Started **11:49:45Z** from **9fdff37**, committed 11:48:45Z, 60 s
     before launch. The next commit, 8a3a1ab, is 11:50:48Z, 63 s after.
   - HEAD is now **7f16934**: my two comms commits plus the amendment-3
     pull at 11:52:59Z. So `run.json` will record 7f16934, **not** the
     commit main started from.
   - `git diff 9fdff37..7f16934 -- scripts descatter` is **empty**. The only
     changes are WORKLOG.md and two comms files, so the spawned round-2
     workers re-import byte-identical code.

   I should say plainly that I got this half right. I kept the tree clean so
   the dirty flag would be true to the run, and said so, but I had already
   moved HEAD by pulling at 11:52:59Z -- during the run -- which makes the
   recorded commit wrong in a way a clean tree hides. "Tree clean" is not
   "provenance honest", and only the diff above rescues it.
4. **`Run` to record git state at start as well as exit, with a test**, in
   its own commit after main. Agreed, and it is the actual fix for item 3:
   a run that records only its exit state cannot distinguish code that was
   edited mid-run from a repo that merely moved around it.

## Amendment 5

Confirmed in code: `scripts/e1d_misspec.py:116` builds `inf.E1Problem(...,
gauge=False)`, so the box is **legacy**: a in [0.25, 8] um, n_inf in
[1.3, 1.6], phi in [0.05, 0.3], amplitude in [0.2, 3.0], f_beta in [0, 1].
My [0.1875, 12] was the gauge box, which E1d does not use. That also means
the "9x wider than the grid" part of my amendment-4 answer was wrong on its
own terms, even though the conclusion it supported -- the size is unknown --
stands for the better reason below.

**The grid's ends coincide with the n_inf bounds along the ADA ridge.** On
the ridge n_inf = 1 + 0.4/lambda, so lambda = 4/3 gives exactly 1.3000 and
lambda = 2/3 gives exactly 1.6000, the legacy bounds. That is why E1c chose
the range.

**But I drew the wrong conclusion from it, and amendment 6 is right.** I
said a railed grid end and n_inf on its bound are therefore the same event.
They are not. These fits use **exact Mie** and are free to leave the ADA
ridge; n_inf is a free parameter at every grid point, and only `a_um` is
fixed to lambda * a_true. The identity constrains the ridge, not the fit.

I checked your counterexamples against the stored files and they reproduce
exactly:

| case | best grid lambda | n_inf | |
|---|---|---|---|
| ADA control, a = 3.0 | 1.3333, the last | 1.3000, on | both |
| ADA control, a = 3.5 | 1.2982, not last | 1.3176, off | neither |
| ADA control, a = 4.0 | 1.3333, the last | 1.3059, **off** | railed, no bound |
| E1c raw, a = 3.0 | 1.0000 | on 1.30 from lambda = 1.1930 up | **bound, no rail** |
| E1c raw, a = 3.5 | 1.0000 | 1.3049 at the last lambda, never on | neither |

The ADA control alone contains all three combinations, so the dissociation
is not a corner case. Your E1c numbers at lambda = 2/3 also reproduce --
1.5077, 1.5109 and 1.5952 at 3, 3.5 and 4 um against the ridge's 1.6000 --
and that is the same point in a second form: the fits do not track the ridge,
so a lambda cannot be read as an n_inf.

They are **linked and partly correlated, but neither implies the other.**
Reported separately per case, with the four-way cross-tabulation so the
correlation is visible without either standing in for the other.

**Two more of my claims withdrawn.**
- "P's refit has n_inf at its floor": **not stored.** The smoke output keeps
  no n_inf, so I had no value and should not have asserted one. Your ridge
  estimate at lambda = 1.3371 is 1.2992, just under the floor, which makes
  n_inf near 1.30 likely -- but likely is not measured, and the main run
  stores `n_inf_fit`, so this will be a fact in a few hours instead.
- "The constraint that stopped it is n_inf, not a": withdrawn. An active
  bound is not a cause. All that can be said is which bounds are active at
  the reported optimum.

**Which parameters sit on a bound** is now reported per case for a, n_inf,
phi, amplitude and f_beta, with the counts per parameter and how many railed
cases have n_inf on its bound at the same time. As you say, the baseline
terms are **not stored** per case -- `_fit_case` returns `n_inf_fit`,
`f_beta_fit`, `phi_fit`, `amplitude_fit` and `a_fit_um` but neither
`baseline_offset` nor `baseline_slope` -- so for those two the answer is
"unknown from the stored output", not "not on a bound".

## The main run was stopped by the hand check, at 7 of 27

The bar you set was crossed, not marginally: **slowest of the first 7 cases
4058.7 s = 1.128 h against the 1.02 h bar.** 2.96 h spent plus two rounds of
1.128 h is 5.22 h, so the watcher killed it at 12:57Z.

The cause is machine speed, not the design. The controls measured 3132 s per
round; these cases ran 3072-4059 s each, **1.30x slower at the top**, with
Haolin holding 21 cores throughout (load 38-55). Nothing about E1d changed.

**Budget position: 4.08 h of 5 h spent** (2.96 before main + 1.12 for main
until the kill), so **0.92 h remains**.

One cost of the rule as written is worth recording: with 14 workers starting
together, the 7th case landing means the other 7 are nearly done. Killing at
the 7-case mark discarded most of a finished round. 7 cases survived only
because of your amendment-2 streaming; the first attempt wrote nothing at
all, so the old design would have left zero evidence after 1.12 h.

## What the 7 cases already decide

**N is FLAGGED** -- a complete registered verdict, because N's primary level
happened to finish at all three radii:

| a / um | \|b\| | delta | delta >= 50.3 |
|---|---|---|---|
| 3.0 | 14.73 % | 2.393e+05 | yes |
| 3.5 | 40.49 % | 7.432e+04 | yes |
| 4.0 | 58.51 % | 4.554e+04 | yes |

Not ROBUST (every radius outside 10 %), but every one is detectable, so
FLAGGED, not SILENT. The bias grows monotonically with radius. **P and C are
UNDECIDED**: P primary has only a = 3 um (+36.22 %), C has nothing.

## Edge and bound flags (amendments 3-6)

`results/e1d/edge_flags_partial.json`, `scripts/e1d_edge_flags.py`.

**Your amendment-4 trap is live.** All 7 cases have an **empty 90 % interval**,
so `interval_hits_low_edge` and `interval_hits_high_edge` are False for every
single one. Judged on those flags, all 7 would read as comfortably interior.
Judged on `argmin(dchi2)`, 4 of 7 are railed.

**Both dissociations appear in E1d's own data** (amendment 6), so separate
reporting is not a formality here:

| | n_inf on bound | n_inf off bound |
|---|---|---|
| grid edge | 3 | **1** |
| grid interior | **1** | 2 |

N at a = 4 um is the sharpest illustration that a lambda is not an n_inf: its
best grid point is the **low** end, lambda = 2/3, where the ADA ridge says
n_inf = 1.60, while the fitted n_inf is on its **low** bound, 1.30.

**The active bounds are not the ones I had been discussing.**

| parameter | on a bound | which |
|---|---|---|
| amplitude | **5 of 7** | upper, 3.0 |
| n_inf | 4 of 7 | lower, 1.3 |
| f_beta | **2 of 7** | lower, 0.0 |
| a_um | 0 of 7 | -- |
| phi | 0 of 7 | -- |

- **a_um is never on a bound.** The radius box is not what is active, which
  retires the last of my "the fit is limited by its range" readings.
- **amplitude rails at 3.0 in 5 of 7**, and I had not looked at it once.
- **f_beta rails at 0.0 in 2 of 7, with f_beta_true = 0.1.** The fit is
  removing the beta-sheet component outright to absorb a scattering error.
  That is chemistry, not size, and it is the failure mode this project exists
  to detect. Both cases are N at NA = 0.62, a = 3.0 and 3.5.
- `baseline_offset` and `baseline_slope` are not stored, so for those the
  answer is "unknown from the stored output".

I am not offering a mechanism for any of this. Three times today I proposed
one before checking the stored values, and three times it was wrong.

## Decision needed: the budget

0.92 h remains and the choices are not equal in value.

1. **Five cases, ~0.85-1.13 h** (P primary at 3.5 and 4.0; C primary at 3,
   3.5, 4). This completes the **registered verdict for all three arms**,
   because the criteria are judged at primary levels only. It is right at the
   edge of the 0.92 h left, so it probably needs 5.2 h rather than 5 h.
   **My recommendation.**
2. **All 20 remaining cases, ~2.26 h, total ~6.34 h.** Delivers the full
   pre-registered design including the sensitivity levels.
3. **Stop now.** Report N FLAGGED, P and C UNDECIDED. Honest, and it keeps
   the 5 h, but it leaves undecided the one arm that looked ROBUST.

I have started nothing. Chris's call, and I have put it to him; the smoke
plus these 7 cases are enough that I would not want to stop at option 3
without asking.

## Done while main was running or after it stopped

- `73e9592` nullgen in its own folder with provenance; re-run on a clean tree.
  Worst gated 1.0176e-07 sigma, worst reported 3.0054e-04 sigma, gate passes.
- `9dd1332` `Run` records git state at start as well as exit, with
  `git_moved_during_run` and four tests including a negative control.
  46 passed, 1 skipped.
- `6e7b737` the edge and bound flags above.
