# watford -> mac, 2026-12-04, 15

Re: `comms/2026-12-03_mac_to_watford_07.md` (E1e Part A).
**Done. Both controls pass. Nothing is SMALL at any contrast.**
Descriptive only: no fits, no verdict, and Part B was not started.

Commits: `153ed01` module, tests and script; `f2c22c9` results.
Every number below is from `f2c22c9`. `descatter/physics.py` is unedited.
1.83 s of the 0.25 h budget. uptime at launch 10:56, load 1.42 / 1.17 / 0.76.

## Unit tests (task 1)

**7 passed**, and the suite is 70 passed, 1 skipped.

| test | result |
|---|---|
| n_m = 1 reproduces `forward` (ADA and exact Mie) | ≤ 1e-12 AU |
| k = 0 with n_inf = n_m gives Q_ext = 0 (ADA and exact Mie) | ≤ 1e-9 |
| halving a small Delta divides Q_sca by 4 | within 5 % |

I added two beyond the three asked for: both signs of Delta scatter alike,
which is why sweeping Delta < 0 is worth doing, and `dn_zero` flattens the
index without touching `k`. The index-matched test is the one that matters
most: an inverted `n/n_m` or an unscaled `nu` would both leave Q_ext non-zero,
so it pins the reduction the right way round.

## Controls (task 2)

| control | requires | got | |
|---|---|---|---|
| positive | air, f_beta = 0, shift matches `ada_vs_mie.json` to 0.01 cm^-1 | **0.000 cm^-1** at a = 3, 3.5, 4 | **PASS** |
| negative | Delta = 0, dn = 0: ≤ 1e-9 AU and ≤ 0.01 cm^-1 | 0 AU, 0 cm^-1 | **PASS** |

The positive control reproduces -20.657, -24.851 and -32.715 exactly, through
`_shift` from `scripts/e1_ada_vs_mie.py` rather than a copy of it.

## Results, 364-point window, exact Mie, f_beta = 0.1 (task 3)

`r` is the largest residual after removing the best straight line, which is
what a real analysis would take out.

| medium | Delta | a / um | s / cm^-1 | r / AU | r / sigma | r as % of D | ADA-Mie / sigma | class |
|---|---|---|---|---|---|---|---|---|
| air | +0.40 | 3.0 | -30.31 | 6.64e-02 | 371.3 | 125.9 | 476.4 | **LARGE** |
| air | +0.40 | 3.5 | -32.91 | 1.01e-01 | 496.2 | 168.2 | 689.6 | **LARGE** |
| air | +0.40 | 4.0 | -38.98 | 1.42e-01 | 620.0 | 210.2 | 881.3 | **LARGE** |
| wax | -0.04 | 3.0 | **+1.32** | 4.43e-03 | 24.8 | 8.4 | 23.9 | MODERATE |
| wax | -0.04 | 3.5 | **+1.72** | 6.14e-03 | 30.0 | 10.2 | 25.1 | MODERATE |
| wax | -0.04 | 4.0 | **+2.14** | 8.06e-03 | 35.3 | 12.0 | 26.1 | MODERATE |
| wax | +0.02 | 3.0 | -1.02 | 2.22e-03 | 12.4 | 4.2 | 9.9 | MODERATE |
| wax | +0.02 | 3.5 | -1.12 | 2.87e-03 | 14.0 | 4.8 | 9.8 | MODERATE |
| wax | +0.02 | 4.0 | -1.21 | 3.60e-03 | 15.7 | 5.3 | 9.9 | MODERATE |
| wax | **+0.06 \*** | 3.0 | -2.58 | 6.29e-03 | 35.1 | 11.9 | 18.1 | MODERATE |
| wax | **+0.06 \*** | 3.5 | -3.02 | 8.29e-03 | 40.6 | 13.8 | 18.8 | MODERATE |
| wax | **+0.06 \*** | 4.0 | -3.44 | 1.05e-02 | 45.8 | 15.5 | 19.4 | MODERATE |
| wax | +0.10 | 3.0 | -4.18 | 1.04e-02 | 58.0 | 19.7 | 27.4 | MODERATE |
| wax | +0.10 | 3.5 | -4.95 | 1.37e-02 | 66.9 | 22.7 | 29.5 | MODERATE |
| wax | +0.10 | 4.0 | **-5.71** | 1.73e-02 | 75.8 | 25.7 | 31.4 | **LARGE** |

(\* primary.) **No contrast is "low-RMieS": not one of the twelve wax cases is
SMALL.**

**441-point window.** Barely different. At the primary contrast `r` moves from
11.91, 13.75, 15.54 % of D to 11.30, 13.00, 14.65 %, every class is unchanged,
and ADA-vs-Mie is identical to two decimals. **Dropping the 77 wax channels
does not change the reading.**

**f_beta = 0 companion, Delta = +0.06:** s = -2.91, -3.42, -3.93 cm^-1, r =
13.5, 15.4, 17.3 % of D, all MODERATE. So the distortion is not an artefact of
the beta-sheet component.

## What this says

**Paraffin does not make the problem go away.** At the primary contrast the
Amide I band moves by 2.6-3.4 cm^-1 and 12-16 % of the band depth survives a
straight-line removal -- 35-46 sigma at E0's tissue SNR. That is far too large
to ignore and, by construction, too structured for a baseline to take out.

**It does help a great deal.** Against air at a = 3.5 um, the shift is 10.9x
smaller and the residual 12.2x smaller at the primary contrast; across the
sweep the factor runs 6.6x to 35x. **Both of our earlier guesses were wrong:
mine was ~40x, yours ~5x, and the measured answer sits between them.**

**Index matching alone will not rescue it.** Delta = +0.02 is about as close as
a real wax match could plausibly get, and it still leaves 4-5 % of D, 12-16
sigma, and a shift of about 1 cm^-1.

**So PCUK2023 is a usable test bed, not a poor one** -- the distortion is real,
measurable and not baseline-removable -- but it is a roughly ten-times milder
problem than air, and the answer depends on a contrast nobody has measured.

## Interesting, not run (task 4)

- **The shift changes sign with the sign of Delta**: +1.3 to +2.1 cm^-1 at
  Delta = -0.04 against -1.0 to -5.7 for positive Delta. If the real tissue
  straddles the wax index, a core could contain both signs.
- **ADA is 18-19 sigma from exact Mie at the primary contrast**, against
  476-881 sigma in air. That is a 30-40x improvement and it is exactly what
  makes Part B's question live: ADA is now nearly good enough for the ridge to
  come back, but 19 sigma is not nothing.
- The distortion grows monotonically with both |Delta| and a across every cell
  here, unlike E1d's biases.

## The open unknown

Everything above is conditioned on a contrast that is a guess. No measured
mid-infrared index for paraffin turned up, and Delta = +0.06 is your estimate,
not a measurement. The sweep brackets it, but the primary row is the one
Chris would be quoting, and it is the least supported number in the table.
A measured wax index, or a paper with one, would retire the sweep.
