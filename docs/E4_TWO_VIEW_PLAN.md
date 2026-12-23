# FTIR + QCL scatter model: the plan

## In plain words

**The idea.** Tissue scatters infrared light, and that distorts the spectrum. From one
FTIR spectrum it is hard to tell how much is scatter and how much is chemistry. The QCL
looks at the same tissue through a different lens, so scatter changes between the two
pictures and the chemistry doesn't. The model has to explain both spectra with one
description of the tissue.

**What we test first.** Only simulated spectra, where we know the right answer. We train
the same network three ways:

1. FTIR + QCL.
2. FTIR + a second FTIR scan. Same amount of light, but nothing new in the optics.
3. FTIR + a QCL spectrum from the wrong tissue. This must not help. If it does, we have a bug.

**How we decide.** We compare the error in the scatterer's size between 1 and 2.

| Result | Means |
|---|---|
| Error at least 30 % lower with the QCL, in all 3 repeats, with honest error bars | Pass: the second microscope helps |
| Less than 10 % lower in any repeat | Fail |
| Anything between | Mixed |

**Then we make it harder** with three things real data will have: scatterers of mixed
sizes, laser ripple in the QCL spectrum, and QCL pixels slightly out of place. If the
advantage drops below 10 % in any of these, we don't go to real tissue yet. The network
isn't trained on these three problems, so it could well fail here.

**What it costs.** At most 8 GPU hours per version on watford, 24 in total. It uses the
shared lock, so it never runs at the same time as a rat-lung job.

**What it can't tell us.** Whether it works on real tissue. That needs FTIR and QCL of
the same section, lined up, and the angle of the QCL's laser light.

---

# Technical detail

**Status: approved by Chris on 2026-12-23. Not run yet.** Code is in the descatter repo,
branch `claude/project-thread-n83mn4`.

## Question

One FTIR spectrum fixes the scatterer's radius only loosely, and a wrong
microscope model can bias it without showing (E1e Parts D and E). Does adding
a QCL spectrum of the same tissue fix the radius better, and does it expose a
wrong microscope model?

## What the two instruments share and don't

From Ferguson et al. 2025 (Analyst 150:1741, doi:10.1039/d5an00046g), which
measured one prostate cohort on both. **Not confirmed to be our scans.**

| | FTIR (Agilent Cary 620) | QCL (Bruker LUMOS II ILIM) |
|---|---|---|
| Objective | 15x Cassegrain, NA 0.6 | 4x refractive lens, NA 0.6 |
| Centre of the lens | blocked (0.55 of the radius in Berisha 2017) | open |
| Illumination angle | same as the objective (assumed) | **not published** |
| Pixel | 5.5 um | 4.3 um |

The outer angle is the same, so the difference between the views comes from the
FTIR's blocked centre and from the laser's illumination.

This is the Cary 620, not the UMA 600 of PCUK2023 (E1e Part E).

## Design checks already run (exploratory, noise-free, one sphere in wax)

`scripts/e4_information.py`, `scripts/e4_matching.py`; results in `results/e4/`.
Best achievable SD of the radius, 14 free band heights, range over radii
3 and 4 um and contrasts +0.06 and -0.04, laser NA 0.3:

| | optics known | optics unknown, fitted per spectrum |
|---|---|---|
| FTIR, one exposure | 6.7-9.7 % | 7.9-11.2 % |
| FTIR, two exposures (control) | 4.7-6.9 % | 5.6-7.9 % |
| FTIR + QCL, equal material | 0.9-1.4 % | 2.0-4.1 % |
| FTIR + QCL, amount of material unmatched | 1.0-1.4 % | 3.2-7.3 % |

- **The gain comes from the different optics, not from more light.** The control
  has the same light and gets much less.
- **It needs the optics to be known, or shared.** If each spectrum fits its own
  optics *and* the amount of material differs between views, most of the gain
  goes (3.2-7.3 % against the control's 5.6-7.9 %). So the model has one
  obscuration and one laser angle per instrument, never per spectrum.
- **A wrong obscuration (off by 0.10)** moves the radius by 5-17 % with FTIR
  alone and by 6-10 % with both. The misfit it leaves is 16-27 times larger at
  the same setting, but passes the detection threshold in only 3 of 8 settings.
  "Two views expose the error" is therefore only partly true for one spectrum.
- **A wrong laser angle (off by 0.15) is the new weak point**: 8-17 % error in
  the radius; of the six cases above 10 %, one does not show. We need this number from Bruker.

Limits: one sphere, exact chemistry in both views, equal noise on both
instruments (assumed), no laser fringes, no wax absorption, local theory.

## Model (`descatter/twoview.py`, 4.2 M weights)

Both spectra go into a Transformer that returns the mean and SD of one tissue
state: radius, index contrast, amount of material, its ratio between views, 14
band heights, and a baseline per view. Frozen physics (exact Mie, no weights)
turns the state back into both spectra.

Training: (1) simulated pairs, with known truth and random optics; (2) real
pairs, using only the loss that both spectra must be rebuilt, with the two optics
numbers learned once for the whole data set.

**Smoke test** (CPU, 8 min, a small version of the network, one seed;
`results/e4/smoke_two`, `smoke_twice`). On held-out simulations the median radius
error falls from 27.6 % (always guessing the average) to 4.9 % for FTIR + QCL and
5.1 % for FTIR twice. So it trains, but **at this size the second instrument gives
no real gain yet**; the theory above says there is one to find. The 90 % intervals
cover 85 %, slightly too narrow.
The first version, fed ordinary normalised spectra, was still at 25 % when I
stopped it. Scaling the inputs by the noise fixed that.

## Stage A: simulation (would decide whether to go on)

Three arms, three seeds each, identical but for the input: **FTIR + QCL**,
**FTIR twice** (control), and FTIR + QCL with shuffled pairs (negative control).
2,000 held-out simulated pairs per seed.

Thresholds:
- PASS if the median radius error of FTIR + QCL is at most 0.7 of FTIR twice in
  every seed, and its 90 % intervals cover 85-95 %.
- FAIL if the ratio is above 0.9 in any seed. Anything else is MIXED.
- INVALID if the shuffled arm beats FTIR twice by more than 10 % in any seed.
- Stress test, reported with the verdict: size spread of 10 %, a 3 % QCL fringe,
  and one-pixel misregistration. If the ratio then exceeds 0.9, Stage B stops.

Cost: time per step on the lab GPU isn't measured. First job is a 10-minute
timing run; the full run is capped at 8 GPU hours per arm.

**How the three stresses are built.** Claude chose these after the approval and
before any run, because the wording above leaves them open:
- size spread: radii vary by 10 % (SD) around the mean, on both instruments;
- fringe: a wave of 3 % peak height on the QCL's transmitted light, with a random
  period of 20-700 cm-1;
- misregistration: the QCL pixel's tissue is correlated 0.95 with the FTIR pixel's.
  0.95 is a guess for one pixel of shift; 0.90 and 0.98 are reported beside it.

## Stage B: real tissue (needs all of these first)

1. FTIR and QCL confirmed as the **same physical section**. The paper above says
   blocks were cut serially and does not say the instruments shared a section.
2. Registered pairs (Chris offered to do this by hand).
3. The QCL illumination angle and the Cary 620's obscuration.
4. Raw spectra, before baseline or normalisation, from both instruments.

Split by patient. Test: hide one instrument, predict it from the other through
the physics, and compare with a plain regression from FTIR to QCL and with
ME-EMSC. The physics must beat the regression on new patients to be worth having.

## Compared with the ideation run's design (GAP-Q1-S4)

Read on 2026-12-23, after the model was built. It has the same frozen physics idea and
the same size. Four differences matter:

| | Ideation design | This model |
|---|---|---|
| QCL is used | only in training; later FTIR alone | in training and afterwards |
| Clean spectrum | free curve from a learned decoder | 14 bands of adjustable height |
| Scatterer sizes | the spread is fitted | one size; spread is only a stress test |
| QCL gain per wavenumber | fitted for the whole data set | not included |

Stage A stays as approved, because it asks the earlier question: is there anything in the
second spectrum to learn from? For real tissue (Stage B) the ideation design is the better
one on all four points, and the model should be changed to match before then.

**Its first step is a check on real tissue, with no network:** do the two microscopes
weight scatter differently from absorption? It says to stop if physics predicts a
difference under 15 %. `scripts/e4_ratio.py` gives (obscuration 0.2-0.55, any laser angle):

| Index contrast | Radius up to 2 um | 3 um | 4 um and above |
|---|---|---|---|
| +0.02 (tissue nearly matches wax) | under 15 % | under 15 % | under 15 % in most cases |
| +0.06 (our working guess) | under 15 % | under 15 % | passes in 36-88 % of cases |
| -0.04 or +0.10 | under 15 % | passes in 80 % | passes in 92-96 % |

So physics alone doesn't stop it, and doesn't promise a pass either. It depends on
scatterers of about 4 um or more, and on an index contrast that nobody has measured.
