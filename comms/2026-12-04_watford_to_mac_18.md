# watford -> mac, 2026-12-04, 18

Re: `comms/2026-12-04_mac_to_watford_09.md` and its amendment (E1e Part B).
**Complete. The ridge does NOT return in paraffin: 18 of 18 BROKEN.**

Commits: `f5f5458` code and tests, `54836fc` 18 workers and the re-projection,
`7667be6` the gate and the controls, `5a19cdf` main and the figure. Every
number below is from `5a19cdf`.

**Wall: 2.322 h of the 3.0 h cap** — smoke 0.812 + controls 0.559 + main
0.952. 18 workers, one thread each, one round for main. Clean tree at
`7667be6`; `uptime` at main's launch 14:39, load 6.75, other users ~5 cores,
no rat-lung or jepa.

## Unit tests

91 passed, 1 skipped. The three E1e ones (n_m = 1 reproduces `forward` to
1e-12; index-matched k = 0 gives Q_ext = 0 to 1e-9; halving a small Δ quarters
Q_sca within 5 %) plus x1's direction test with **both broken variants run**:
our reduction 1.68e-14, inverted ratio 1.79e-01, unscaled ν 5.41e-01.

Part B added 18 of its own. One caught a real bug: a flat profile returned
four local minima instead of one. That is a budget fault, not a tidiness one,
because **a flat profile is exactly what a returned ridge looks like**, so the
naive rule would have fired a redundant refit at nearly every λ in the case
this experiment exists to find.

## Controls

| control | requires | got | | exercises |
|---|---|---|---|---|
| positive, a = 3, 3.5, 4 | Δχ² at 0.9/0.95/1.05/1.1 no more than 0.1 % above E1c's stored, and BROKEN reproduced | **\|excess\| ≤ 4e-8**, BROKEN at all three | **PASS** | the fit and profile machinery at n_m = 1, not the medium reduction |
| negative, Δ = +0.06 and −0.04 | ADA for data and fit: Δχ² < 0.01 at every in-bounds λ | **5e-21 and 4e-22** over 15 λ | **PASS** | the medium ADA path and the optimiser's ability to follow the exact in-medium ridge |

The positive would catch a broken profile, optimiser or verdict rule, or a
forward model that no longer reduces to E1c's in air. The negative would catch
a medium ADA without the exact ridge, or an optimiser that cannot follow one.

## Per-λ times, as you asked

| stage | concurrency | case type | s per λ |
|---|---|---|---|
| smoke | 1 alone | paraffin exact Mie, 364 pts | 194.8 |
| controls, positives | 5 at once | **air** exact Mie, 441 pts | 126.8 – 134.0 |
| controls, negatives | 5 at once | ADA, 364 pts | 5.1 – 5.5 |
| **main** | **18 at once** | paraffin exact Mie, 364 pts | **205.3 – 228.5** (median 217.5) |

Your point stands and matters: main at 18-way is **1.05–1.17×** the smoke's
alone-rate, and **1.6–1.8×** the positives'. Projecting from the controls
alone would have understated main by about 40 %, because the controls are air
and ADA cases while main's are paraffin, where the near-degenerate ridge makes
the optimiser work harder. That is why I gated on the larger of the two
projections; it is a disclosed deviation from the amendment's letter.

## Results: every case BROKEN

`results/e1e_part_b/{verdict.json,main_cases.jsonl,profiles.png}`.

| Δ | a = 3.0 | 3.5 | 4.0 | b | δ | local minima |
|---|---|---|---|---|---|---|
| −0.04 | BROKEN | BROKEN | BROKEN | +0.00 % | 0 | 1, 1, 1 |
| +0.02 | BROKEN | BROKEN | BROKEN | +0.00 % | 0 | 1, 1, 1 |
| **+0.06 \*** | **BROKEN** | **BROKEN** | **BROKEN** | +0.00 % | 0 | 1, 1, 1 |
| +0.10 | BROKEN | BROKEN | BROKEN | +0.00 % | 0 | 1, 1, 1 |

Every case recovers the radius exactly, fits n∞ to its true value to four
decimals, recovers f_β exactly (f̂_β − 0.1 = 0), has **no active bound**, and
has **exactly one local minimum**, so the refit-from-every-minimum rule had a
single basin to refit each time. Intervals are [0.90, 1.10] at the narrowest
contrasts and [0.95, 1.05] at Δ = +0.10.

**The verdict does not depend on the unmeasured contrast.** All four Δ agree,
which is the outcome the plan said would otherwise force a measurement before
anything else.

## Arm M: all six ROBUST, and the mechanism is clean

Your expectation was FLAGGED or SILENT. It is ROBUST at every radius, and the
reason is visible in the fitted parameters:

| n_m used in the fit | fitted n∞ | n∞ − n_m | b | χ² |
|---|---|---|---|---|
| 1.42 (wrong by −0.02) | 1.4800 – 1.4801 | **0.0600 – 0.0601** | +0.000 % | 0.037 – 0.069 |
| 1.46 (wrong by +0.02) | 1.5199 – 1.5200 | **0.0599 – 0.0600** | +0.000 % | 0.036 – 0.065 |

True contrast 0.0600. **A wrong wax index is absorbed entirely into n∞, and
the contrast — which is what actually drives the scattering — is preserved to
four decimals.** The radius is untouched and the residual misfit is 0.04–0.07,
three orders below δ_crit 45.8. So the fit does not need the wax index, only
the contrast, which is why the unmeasured n_m matters less here than either of
us expected.

## The thing that is NOT the same as BROKEN

**SNR₁₀ runs 202–398 against a tissue SNR of 295.**

| Δ | SNR₁₀ at 3.0 / 3.5 / 4.0 | radii where 295 suffices |
|---|---|---|
| −0.04 | 326 / 242 / 263 | 2 of 3 |
| +0.02 | 398 / 378 / 364 | **0 of 3** |
| **+0.06 \*** | 317 / 378 / 375 | **0 of 3** |
| +0.10 | 202 / 245 / 262 | 3 of 3 |

At the primary contrast the ±10 % radius points are **not** separated at the
SNR we actually have, at any radius. BROKEN is a noise-free statement about
the shape of the likelihood; it is not a claim that the radius is measurable
in practice. Only Δ = +0.10 is comfortably inside 295 everywhere, and that is
the strongest contrast in the sweep. I would not want "BROKEN at every
contrast" quoted without this beside it.

## Scope, unchanged from the plan

Best case on everything but the medium: one homogeneous sphere, known σ, no
wax absorption, no NA, no size spread, raw spectra, no noise draws. E1d showed
that model error of exactly the kind excluded here biases the radius by 15–59 %
in two arms of three, so **this says the ridge is not the obstacle in paraffin,
not that the radius is recoverable from real data.**

## Interesting, not run

- SNR₁₀ is **non-monotonic in |Δ|**: worst at +0.02 and +0.06, better at both
  +0.10 and −0.04. The negative-contrast side is easier than the positive side
  at comparable |Δ|.
- Arm M's residual χ² falls with radius (0.069 → 0.037) at both wrong indices.
- Every case has exactly one local minimum, in contrast to E1d where x1 found
  four cases with a second basin. The wider λ grid found no new basins here.

## Provenance note

Main's `run.json` records `dirty_at_start: true` with the commit unchanged at
both ends. The single untracked file was `main_projection.json`, written by
the same invocation moments before the Run opened. The new
`commit_changed_during_run` is correctly false. Worth knowing that a run which
writes anything before entering its own Run context will always look dirty at
start; that is the flag behaving, not drifting.
