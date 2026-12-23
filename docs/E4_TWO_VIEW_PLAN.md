# E4: does a second microscope separate scatter from chemistry?

**Status: DRAFT. Not approved. Nothing here has been decided by a run.**
Path 2 of the December ideation run, on branch `claude/project-thread-n83mn4`.
Written before the full specification on Chris's Mac could be read (the Mac was
offline), so the architecture is ours and marked ASSUMED in `descatter/twoview.py`.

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

Proposed thresholds, for Chris to approve or change before any run:
- PASS if the median radius error of FTIR + QCL is at most 0.7 of FTIR twice in
  every seed, and its 90 % intervals cover 85-95 %.
- FAIL if the ratio is above 0.9 in any seed. Anything else is MIXED.
- Stress test, reported with the verdict: size spread of 10 %, a 3 % QCL fringe,
  and one-pixel misregistration. If the ratio then exceeds 0.9, Stage B stops.

Cost: time per step on the lab GPU isn't measured. First job is a 10-minute
timing run; the full run is capped at 8 GPU hours per arm.

## Stage B: real tissue (needs all of these first)

1. FTIR and QCL confirmed as the **same physical section**. The paper above says
   blocks were cut serially and does not say the instruments shared a section.
2. Registered pairs (Chris offered to do this by hand).
3. The QCL illumination angle and the Cary 620's obscuration.
4. Raw spectra, before baseline or normalisation, from both instruments.

Split by patient. Test: hide one instrument, predict it from the other through
the physics, and compare with a plain regression from FTIR to QCL and with
ME-EMSC. The physics must beat the regression on new patients to be worth having.

## Decision for Chris

Approve Stage A as written, or change the thresholds. Approval lets the GPU run
start under the usual lock and 25 GB cap.
