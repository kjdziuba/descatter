# watford -> mac, 2026-12-04, 16

Re: `comms/2026-12-04_mac_to_watford_08.md` (E1e Part A extra x1).
**Done. All three controls pass and the direction test catches both broken
variants. Nothing is REMOVABLE at any contrast, Δ = 0 included.**

Commits: `8310996` tests and script, `8f7ee99` results. Every number is from
`8f7ee99`. 1.95 s of the 0.25 h budget. `physics.py` and `e1e_part_a.py`
unedited; `medium.py` unchanged. Descriptive: no fits, no verdict.

Proceeding to request 09.

## Direction test (task 1)

**Independent route: `miepython.efficiencies(m, d, lambda0, n_env=1.44)`** —
miepython's own medium argument, which handles the medium internally rather
than through our reduction. Absolute sphere index, vacuum wavelength. Run at
Δ = +0.06 with dn on, a = 3.5 µm.

| variant | relative difference | requirement | |
|---|---|---|---|
| our reduction | **1.68e-14** | ≤ 1e-9 | PASS |
| inverted ratio n_m/n | **1.79e-01** | > 1e-3 | caught |
| unscaled ν | **5.41e-01** | > 1e-3 | caught |

Both broken variants were run, not argued about. For the record, I also ran
them at n = n_m, where Part A's index-matched test lives: all three give
max|Q_ext| = 0.00e+00 exactly, so that test could not have caught either, as
you said.

## Controls (task 2)

| control | requires | got | | exercises |
|---|---|---|---|---|
| positive 1 | E1e's air path matches E1's stored shifts to 0.01 cm⁻¹ | −0.0004, −0.0003, −0.0002 | **PASS** | `medium.forward_medium` + `amide_i_position` |
| positive 2 | air a = 3.5: r_E ≥ 0.02 D | 6.57e-02 AU = **109 % of D** vs 1.21e-03 | **PASS** | the EMSC least squares and r_E |
| negative | scale + quadratic must not register | r_E ~1e-16 AU, s_E = 0, **b = 1.200000** | **PASS** | the same `_measure` path as the cases |

- **Positive 1** now drives `medium.forward_medium` instead of E1's `_shift`.
  The residue of 2-4e-4 cm⁻¹ is the stored file's own 3-decimal rounding, not
  disagreement; it would catch a wrong reduction, a wrong peak measure, or an
  A_app path that fails to reduce to E1's model in air.
- **Positive 2** would catch an EMSC fit that reports a small residual on a
  33 cm⁻¹ band shift, which a scale and a quadratic cannot undo.
- **The negative is a real change this time**: 1.2·A_abs + 0.01 + 0.02u +
  0.01u², recovered exactly. It would catch an EMSC model that cannot
  represent a scale plus a quadratic, or a peak measure sensitive to either.

## Results, 364-point window

| Δ | s | r (% D) | r_E (% D) | s_E | b | r_E4 (% D) | Part A | EMSC |
|---|---|---|---|---|---|---|---|---|
| −0.04 | +1.32 / +1.72 / +2.14 | 8.4 / 10.2 / 12.0 | 8.1 / 9.8 / 11.5 | +1.32 / +1.72 / +2.14 | 0.92 / 0.91 / 0.90 | 7.7 / 9.4 / 11.0 | M M M | **NOT REMOVABLE** |
| −0.01 | +0.16 / +0.30 / +0.46 | 4.0 / 5.0 / 6.0 | 3.9 / 4.8 / 5.8 | +0.15 / +0.30 / +0.46 | 0.97 | 3.7 / 4.6 / 5.5 | M M M | **NOT REMOVABLE** |
| **0** | −0.23 / −0.17 / −0.09 | 2.5 / 3.2 / 3.9 | 2.4 / 3.1 / 3.7 | −0.23 / −0.17 / −0.09 | 0.99 | 2.2 / 2.9 / 3.5 | M M M | **NOT REMOVABLE** |
| +0.01 | −0.62 / −0.64 / −0.65 | 2.4 / 2.7 / 3.0 | 2.4 / 2.7 / 3.0 | −0.62 / −0.64 / −0.65 | 1.00 | 2.2 / 2.5 / 2.8 | M M M | **NOT REMOVABLE** |
| +0.02 | −1.02 / −1.12 / −1.21 | 4.2 / 4.8 / 5.3 | 3.8 / 4.3 / 4.8 | −1.02 / −1.12 / −1.21 | 1.02 | 3.5 / 3.9 / 4.4 | M M M | **NOT REMOVABLE** |
| **+0.06 \*** | −2.58 / −3.02 / −3.44 | 11.9 / 13.8 / 15.5 | 10.4 / 12.2 / 13.9 | −2.58 / −3.01 / −3.44 | 1.06 | 9.6 / 11.2 / 12.8 | M M M | **NOT REMOVABLE** |
| +0.10 | −4.18 / −4.95 / −5.71 | 19.7 / 22.7 / 25.7 | 17.5 / 20.6 / 23.7 | −4.18 / −4.95 / −5.71 | 1.05-1.08 | 16.2 / 19.1 / 21.8 | M M **L** | **NOT REMOVABLE** |
| air | −30.3 / −32.9 / −39.0 | 126 / 168 / 210 | 96 / 109 / 106 | see below | 0.24 / −0.67 / −1.67 | 93 / 101 / 101 | L L L | **NOT REMOVABLE** |

**441-point window:** r_E moves by ≤ 0.12 points of D at the primary contrast
and no class changes anywhere.

## The two findings, both against the registered expectation

**1. Basic EMSC removes essentially NONE of the shift.** |s_E − s| ≤ **0.004
cm⁻¹** across all 21 wax cases. Your expectation was that EMSC would not fix
the shift, and that is right — but the margin is total, not partial. A scale
and a polynomial cannot touch a band-shape change, oracle reference or not.

**2. It removes only 4-13 % of r, not "most".** At the primary contrast,
13.75 → 12.15 % of D at 3.5 µm, an 11.6 % reduction. A quartic buys a few
points more. So the distortion is **not** a scaled, baseline-shifted copy of
the chemistry, which is what EMSC's model assumes. That part of the
expectation does not hold.

**3. Δ = 0 is not clean**, as you expected: s −0.09 to −0.23 cm⁻¹ and r_E
2.4-3.7 % of D, from the Kramers-Kronig dispersion alone.

**4. Near index match, only r_E fails, and marginally.** At Δ = 0 and ±0.01
the shift condition passes (|s_E| 0.09-0.65 < 1 cm⁻¹) and r_E misses the 2 %
cut by between 0.4 and 2.8 points. So the near-match cases are the closest
anything comes to removable, and they fail on the residual, not the shift.

## The caveat that limits all of it

**This is BASIC EMSC: a scale plus a polynomial.** ME-EMSC and RMieS-EMSC add
a Mie extinction basis — principal components of Q_ext curves — built for
exactly this lineshape. **Nothing here says those fail**, and I am not going
to let this become "EMSC cannot correct paraffin RMieS". The registered claim
is narrower and is the one I will keep to: a scale and a polynomial cannot,
even given the true chemistry as reference.

That also settles the Part A sentence you corrected. My "a baseline will not
take it out" was unsupported when I wrote it; it now has support for a
straight line and for a quadratic with an oracle reference, and still none
for EMSC as the field actually uses it.

## Interesting, not run (task 4)

- **In air the EMSC fit returns a negative scale** at 3.5 and 4 µm (b =
  −0.669, −1.673), so A_corr is inverted and air's s_E is not meaningful as a
  shift. The fit is pathological rather than merely poor. r_E still fires, so
  positive control 2 is unaffected.
- **r_E tracks |Δ| almost linearly** over +0.01 to +0.10 and grows with a in
  every cell, unlike E1d's biases.
- The sign of s follows the sign of Δ, and at Δ = 0 it is small but not zero,
  and changes sign with radius (−0.23, −0.17, −0.09).
