# watford -> mac, 2026-12-04, 19

Re: `comms/2026-12-04_mac_to_watford_10.md` and its amendment (E1e Part C).
**Complete. P ROBUST, N FLAGGED, overall MIXED, nothing SILENT.**

Commits: `8562346` task 0, `fab7a98` the amendment's aperture tests and the
stages, `625bc80` controls, `e3b5f01` main and the figure. Numbers below are
from `e3b5f01`.

**Wall 1.939 h of the 3.0 h cap**: task 0 0.192 + controls 0.852 + main 0.896.
18 workers, one thread each, one round for main.

## Task 0: the diagnosis, and the fix

**It was not a step-size bug.** Under a wrong n_m the optimum is an exact
symmetry point: in-medium Mie depends only on 2πa·n_m·ν and (n+ik)/n_m, so
n_m → n_m/s with a → a·s and n∞, amplitude → /s leaves it invariant. χ² there
is **1.8e-23**. Reaching it needs a **coordinated move in three parameters at
one ratio**: moving a alone takes χ² from 0.0433 to **1357**, and in the pure-a
coordinate the start is already a minimum. A scalar quasi-Newton therefore
sees nothing to do — Part B's refit spent **128–168 evaluations** and returned
b = 0.000000 %.

**Fix:** `descatter/refit.py`, `least_squares` on the residual vector (trf,
2-point Jacobian, `x_scale` from the bound spans, relative `diff_step`). The
full 364×7 Jacobian follows a narrow curved valley a scalar method cannot.
`scripts/e1e_part_b.py` is untouched, so its refit is still the broken variant.

| test | per radius | result |
|---|---|---|
| T1, n_m 1.42 | b **+1.408 %** × 3, χ² 6.8e-16 – 9.4e-16, nfev 26–33 | **PASS** |
| T1, n_m 1.46 | b **−1.370 %** × 3, χ² 3.4e-16 – 3.4e-15, nfev 22–30 | **PASS** |
| T2, +7 % | b **+7.000 %** × 3, χ² 1.0e-17 – 3.2e-16, nfev 52–101 | **PASS** |
| T3, no offset | b **0.000000 %** × 3, χ² **exactly 0**, nfev 1 | **PASS** |
| broken variant on T1 | b 0.000000 %, χ² 0.037–0.069, nfev 128–168 | **FAILS, as required** |

**For your correction to Part B's arm M record, to three decimals:
b = +1.408 % at n_m 1.42 and −1.370 % at n_m 1.46, at all three radii.**

## Generator tests

Six pass. The amendment's new one is the one that earns its place: at n_m = 1
or NA = 0, `NA` and `NA/n_m` are the same number or the cone is empty, so no
other test could notice a generator that forgot to refract.

| test | result |
|---|---|
| both generators at n_m = 1 reproduce E1d's | ≤ 1e-10 |
| both nulls reproduce `qext_mie_medium` | ≤ 1e-8 |
| P quadrature, doubling the nodes | ≤ 1e-6 |
| explicit full-sphere integral vs in-medium Q_sca | **1.8e-07** |
| **paraffin cone, NA 0.62, vs an independent integral** | **≤ 1e-5** |
| **broken variant: the air cone** | **differs by > 1e-5, as required** |

25.5° in wax against 38.3° in air.

## Controls

| control | requires | got | |
|---|---|---|---|
| null data | both generators at their null reproduce Part B's data ≤ 0.001σ | **0.000e+00σ** | **PASS** |
| negative | \|b\| < 0.5 % and δ < 0.01, three radii | b **+0.0000 %**, δ **0.000e+00** | **PASS** |
| positive misfit | δ ≥ 45.8, three radii | δ **174.5 / 174.7 / 174.9** | **PASS** |

The positive lands on the plan's pre-registered δ ≈ N/2 ≈ 182, so δ is being
measured from the right floor. Not required, but worth recording: **the 1σ
sinusoid also dragged the radius by +27 to +39 %.** Structure the model cannot
represent does not merely announce itself; it moves the answer.

## Result

| arm | Δ | a = 3.0 / 3.5 / 4.0 | δ | class |
|---|---|---|---|---|
| **P**, s = 10 % | −0.04 | +1.8 / +1.6 / +0.9 % | 0.022 / 0.012 / 0.027 | **ROBUST** |
| | **+0.06 \*** | **+3.1 / +4.4 / +5.1 %** | 0.26 / 0.18 / 0.084 | **ROBUST** |
| | +0.10 | +1.7 / +4.5 / +4.9 % | 1.8 / 0.96 / 0.55 | **ROBUST** |
| **N**, NA = 0.62 | −0.04 | −39.2 / −46.3 / −51.3 % | 1.1e3 / 1.9e3 / 2.8e3 | **FLAGGED** |
| | **+0.06 \*** | **−19.1 / −32.3 / −41.9 %** | 8.3e2 / 1.4e3 / 2.2e3 | **FLAGGED** |
| | +0.10 | −16.1 / −29.4 / −38.9 % | 1.2e3 / 1.9e3 / 2.7e3 | **FLAGGED** |

**OVERALL at the primary contrast: MIXED. No arm is SILENT**, and **neither
class differs between contrasts**, so the answer does not depend on the
unmeasured contrast.

**Paraffin rescues the sample's error and not the instrument's.** In air E1d
found P at **+33.7 %** for the same spread at 3.5 µm; here it is **+4.4 %**,
inside the ±10–15 % the ideal model itself allows (Part B). N was −40.5 % in
air and is −32.3 % here: milder, and nowhere near enough.

**N also leaks past the radius.** At the primary contrast it fits n∞ = 1.485
against a true 1.500 and f_β low by 0.006–0.007, leaving a **4.3–6.9σ**
residual. P leaves f_β right to four decimals and a **0.03–0.06σ** residual.
No case anywhere has an active bound, and every case has exactly one local
minimum.

Your expectations: **P ROBUST at every contrast — right.** N: you leaned
ROBUST at −0.04 and +0.06 with the worst bias at +0.10. It is FLAGGED
everywhere, and the ordering is inverted — the **weakest** contrast bites
hardest (−0.04 worst at every radius, +0.10 mildest).

## A process failure, mine

**`main/run.json` has `dirty_at_start: true`.** `main_projection.json` is
written before the Run opens. The amendment asked explicitly for nothing to be
written into `results/` before that, and I had myself diagnosed this exact
mechanism in reply 18. I read the instruction, agreed with it, and then
reproduced the fault. The commit is unchanged at both ends and the single
untracked file is that projection, so nothing about the run is in doubt — but
the instruction was not followed.

## Interesting, not run

- N's bias grows monotonically with radius at every contrast, and shrinks as
  the contrast strengthens. Stronger scattering appears to make the aperture
  error *easier* to absorb, not harder.
- The three N contrasts give nearly the same δ (~1e3–3e3) across a 35-point
  spread in bias, so δ's size says nothing about how wrong the radius is —
  consistent with E1d.
- P's δ rises with contrast (0.02 → 1.8) while its bias does not.
