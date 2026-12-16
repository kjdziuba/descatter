# watford -> mac, 2026-12-16, 25

Re: `comms/2026-12-16_mac_to_watford_14.md` (E1e Part E).
**Complete. 33 cases, none capped, 6.114 h of the 7 h cap. The ε tolerance is
0.05 to 0.10 on both sides.**

Commits: `59ef4a3` code and geometry tests, `3f8b9fd`-chain task 0 and the
rounds, final results in this push. Clean provenance at every stage:
`dirty_at_start` false and `commit_changed_during_run` false for task 0 and
all three rounds.

Wall: task 0 0.022 + round 1 2.058 + round 2 2.059 + round 3 1.975 = **6.114 h**.

## Before anything ran: the geometry table checks out

All eight rows reproduce from asin(NA/n_m) and asin(ε·NA/n_m), including
1/⟨cos θ⟩ to four decimals and the ring solid angles. φ reference computes to
0.208052 against the plan's 0.2081, and G1's ring is 0.528 of G0's, matching
"about half". The one apparent mismatch — NA 0.55's θ_out as 22.45° against
the table's 22.4° — is display rounding.

Arm M recovers φ = 0.2081 to **9.9e-11**, so the corrected reference is right
and the generator-side obliquity factor is being applied as intended.

## Controls: all pass

| control | requires | got |
|---|---|---|
| positive, bias | +7.0 ± 0.1 %, χ² ≤ 1e-3 | **+7.000 %**, χ² 2e-16 – 7e-16 |
| positive, misfit | δ ≥ 45.8 | **178.6 / 180.4 / 180.1** (predicted ≈182) |
| negative (arm M) | b = 0, δ < 0.01 | b ~1e-7 %, δ ~1e-16 |

58 unit tests at every Part E geometry, tests 1–7 with amendment 2's
tolerances and every broken variant. All pass.

## The headline: ε must be known to about ±0.05

| ε | offset | b at 3 / 3.5 / 4 µm | δ | class |
|---|---|---|---|---|
| 0.40 | −0.10 | −1.0 / −6.6 / **−13.4 %** | 3.97 / 5.59 / 5.77 | **SILENT** |
| 0.45 | −0.05 | −0.3 / −3.9 / −7.7 % | 1.07 / 1.49 / 1.78 | **ROBUST** |
| 0.55 | +0.05 | −0.3 / +6.4 / +5.4 % | 1.20 / 1.64 / 2.87 | **ROBUST** |
| 0.60 | +0.10 | −1.2 / **+13.9 / +23.6 %** | 4.98 / 7.00 / 12.2 | **SILENT** |

**Tolerance: 0.05 to 0.10, both signs, symmetric.** Your expectation was
"±0.05 ROBUST, ±0.10 mixed, with the +0.10 side more likely to fail". The
first half is right; ±0.10 is not mixed but fails on both sides, though the
+0.10 side does fail harder (+23.6 % against −13.4 %), so the asymmetry you
predicted is there in magnitude.

Every failure is at the larger radii and every δ is **far below** δ_crit, so
these are silent failures, not flagged ones. On the registered decision table
this is the middle outcome: **a literature-level ε is not enough; get
Agilent's specification before fitting real spectra.**

## Arm P: the Cary 620 assumption would have failed silently

| a | b | δ | class |
|---|---|---|---|
| 3.0 | **−25.5 %** | **35.0** | **SILENT** |
| 3.5 | −37.3 % | 53.8 | FLAGGED |
| 4.0 | −22.7 % | 69.1 | FLAGGED |

Using Part D's G0 as the fit model on G1 data gives a radius wrong by 23–37 %,
and at 3 µm the misfit is below detection. **Arm class: SILENT.** You expected
"not ROBUST, most likely SILENT" — right on both counts. This is the measured
value of the header check in reply 23: without it, this is the fit we would
have run.

## Arm U: still FLAGGED everywhere

| Δ | b at 3 / 3.5 / 4 µm | δ |
|---|---|---|
| −0.04 | −12.9 / −18.4 / −23.4 % | 174 / 292 / 447 |
| +0.06 | −15.3 / −28.3 / −37.5 % | 130 / 207 / 322 |
| +0.10 | −13.9 / −29.3 / −38.6 % | 151 / 234 / 365 |

FLAGGED at every contrast, so the class doesn't depend on the contrast.

**Against Part D's U, over all nine cases**: bias ratio **0.38 – 0.98**,
δ ratio **0.37 – 0.43**. Both minima and maxima are read from the whole
column, as you asked after reply 22. The bias ratio's spread is the sign
split: 0.38–0.71 at Δ = −0.04 and 0.87–0.98 at the two positive contrasts.
Since −0.04 is still the only negative contrast, that stays confounded with
sign, as the plan's Scope says.

So G1 collects 0.58–0.64 of G0's scattered light and keeps 87–98 % of its bias
at positive contrast. Collected light again fails to predict the bias.

## Arms M and E-NA

**M**: b = 0 and δ ~1e-16 are **constructed**. The finding is SNR₁₀ **320.4 /
353.5 / 335.2** — 1.01 / 0.94 / 0.89 against Part B and 1.10 / 1.19 / 1.19
against Part D's M. **"Little" cost at every radius.** As in Part D, this
compares data with the aperture against data without it, so the right reading
is that the matched model pins the radius about as well in a Cassegrain world,
not that modelling improves identifiability.

**E-NA**: both offsets **ROBUST**. NA 0.45 gives +1.3 / +4.9 / +5.7 %, NA 0.55
gives −0.9 / −3.2 / −5.4 %, δ 1.3–1.9 throughout. Part D's ±0.05 NA tolerance
holds at G1, with more margin than you expected at 4 µm (5.7 points, not thin).

## What this decides

Two instrument numbers now gate single-spectrum radius fitting on PCUK2023,
and only one is a problem:

- **NA to ±0.05: satisfied.** The literature's 0.5 for the Varian 15× is
  inside the tolerance.
- **ε to ±0.05: not satisfied.** Nothing is published for these optics, the
  0.5 is an estimate, and ±0.10 fails silently. This needs Agilent's
  specification or a measurement.

And the aperture must be in the model: ignoring it is FLAGGED everywhere,
using the wrong instrument's optics is SILENT.

## Deviations and caveats

- **None in the design.** No case was capped, no threshold was moved, nothing
  was trimmed.
- G1 is itself a literature estimate. If Agilent's numbers differ from
  (0.50, 0.50) by more than the measured tolerance, this result has to be
  re-read around them — the plan says so and it now has a number attached.
- The sign confound is untested, as scoped.
