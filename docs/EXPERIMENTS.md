# Experiments (pre-registered)

**Status values:** DRAFT → APPROVED (Chris) → RUNNING → DONE or ABANDONED.

Thresholds are fixed once an experiment is APPROVED. Any later change goes
below the experiment as a dated amendment with the reason.

---

## E0: environment and data smoke test (watford)

**Status:** APPROVED (no decision rides on it)

1. **Environment.** Create a venv at `~/Projects/descatter/.venv` (Python 3.12
   from `/opt/anaconda3`).
   - Install the torch CUDA build that matches the driver (rat-lung's venv
     has torch 2.14.1+cu130).
   - Then run `pip install -r requirements.txt`.
   - Record all versions in the watford row of `docs/machines.md`.
2. **GPU check.**
   - Run `nvidia-smi` and check `torch.cuda.is_available()`.
   - Run one small matmul while holding the rat-lung lock and with the 25 GB
     cap (see CLAUDE.md).
   - Record free VRAM. Skip the matmul if the lock is held, and say so.
3. **Download** Zenodo 10.5281/zenodo.17672476 (about 1.7 GB) to
   `~/descatter_data/pcuk2023_sample/` and verify the md5 checksums Zenodo
   lists.
4. **Inspect one raw core** (`*_raw.h5`). Report:
   - HDF5 keys, array shapes and dtypes;
   - wavenumber range and spacing (`wavenumbers_raw.npy`);
   - absorbance range over tissue pixels;
   - a noise estimate per tissue pixel: robust SD of first differences over
     1800–1900 cm⁻¹ divided by √2. Report the median and the 10th and 90th
     percentiles.

   Save a quick-look figure to `results/e0/`: mean ± SD raw spectrum over
   tissue, plus a map of the Amide I peak position.
5. **Define "preprocessed".** Find out what the non-raw files are, using the
   paper (doi:10.1021/acs.analchem.5c04765) or
   github.com/lyyraaa/pcuk2023_dataset_creation, and record it.
6. **Isilon check.** This is read-only and must take at most 2 minutes
   (`timeout 120`).
   - Is PCUK2023 or BR20832 already under `/mnt/isilon-gardner`? For example:
     `find /mnt/isilon-gardner -maxdepth 4 \( -iname '*pcuk*' -o -iname '*BR20832*' \)`.
   - Report the paths and copy nothing.

**Done when:** the venv works with CUDA, the sample is verified, and
`results/e0/summary.json` and the figure are committed.

---

## E1: is RMieS identifiable from one spectrum? (sphere model, simulation only)

**Status:** DONE (2026-11-24). **Verdict: MIXED**, as predicted before the
grid ran. See "Result" at the end of E1. It was approved by Chris on
2026-11-24 (relayed by the mac), under the n∞ amendment of 2026-11-09 and the
two additions of 2026-11-24. The machinery is valid (06d0827).

**Question (H1).** Under the sphere model, can one spectrum distinguish
"α-helix + large scatterer" from "β-sheet + small scatterer"? And does
standard preprocessing destroy that ability?

### 1. Forward model

Write it in `descatter/physics.py`: PyTorch, float64, differentiable.

**Chemistry.** A Lorentz-oscillator tissue spectrum whose Amide I mixes two
lineshapes, weighted by f_β ∈ [0, 1]:
- an α-helix lineshape (≈1656 cm⁻¹);
- a β-sheet lineshape (≈1630 cm⁻¹ major and ≈1690 cm⁻¹ minor).

If `legacy/rmies_sim.py` (Lesson 1) is in the repo, port its 14-oscillator set
and use it. Otherwise build an equivalent set over 950–1800 cm⁻¹ and document
it here as an amendment.

**Refractive index.** n(ν) = n∞ + Δn(ν), with Δn obtained from k(ν) by FFT
Hilbert transform (Kramers–Kronig). Pad the spectrum to avoid edge
artefacts.

**Extinction** of a homogeneous sphere of radius a:
- van de Hulst ADA with a complex index (fast path, used for inference);
- exact Mie via miepython (reference, used for validation).

**Apparent absorbance**, counting scattered light as lost:
A_app = −log10(1 − φ·Q_ext), where φ ∈ (0, 1) is a geometric fill factor. Add
a linear baseline and Gaussian noise.

### 2. Unit tests (must pass before step 3)

- **Kramers–Kronig:** the FFT-Hilbert Δn matches the analytic Lorentz Δn over
  950–1800 cm⁻¹, with correlation ≥ 0.99 and scale factor between 0.98 and
  1.02.
- **Mie curve:** non-absorbing ADA has its first maximum Q ≈ 3.17 at ρ ≈ 4.09
  and a minimum Q ≈ 1.54 at ρ ≈ 7.62, each within ±1 %.
- **ADA vs exact Mie:** report the agreement over a ∈ [0.5, 8] µm (not
  pass/fail) and note where ADA deviates.
- **Lesson 1 reproduction** (only if `legacy/rmies_sim.py` is present): the
  apparent Amide I peak maximum shifts by −8, −18, −32 and −50 cm⁻¹ at
  a = 1, 2, 3 and 4 µm, each within ±3 cm⁻¹.

### 3. Inference

Write it in `descatter/infer_e1.py`.

**Parameters:** θ = (f_β, a, φ, amplitude, baseline offset, baseline slope).
n∞ is fixed at 1.40 in inference (amended 2026-11-09; see the n∞ amendment
at the end of E1). The simulated data are unchanged.

**Priors:** all uniform:
- f_β ∈ [0, 1]
- a ∈ [0.1875, 12] µm (was [0.25, 8] with n∞ free; amended 2026-11-09)
- n∞ fixed at 1.40 (was free in [1.30, 1.60]; amended 2026-11-09)
- φ ∈ [0.05, 0.30] (narrowed from [0.05, 0.9] on 2026-11-06; see the φ note
  at the end of E1)
- amplitude ∈ [2/15, 4] (was [0.2, 3] in the code; amended 2026-11-09)
- baseline offset ∈ [−0.5, 0.5], baseline slope ∈ [−1, 1]

**Noise** (redesigned 2026-11-06; see the redesign at the end of E1): σ is set
per radius so that the Amide I signal-to-noise matches tissue:
σ(a) = D(a) / 295.
- **295** is E0's tissue SNR: the median raw Amide I peak (0.324 AU, baseline
  included) over the median noise (1.097e-3 AU), core s10_c048
  (`results/e0/summary.json`).
- **D(a)** is the Amide I *absorption* depth of the same sphere with
  scattering switched off. Evaluate the forward model with n∞ = 1 and Δn = 0,
  keeping κ(ν), φ = 0.2, amplitude 1 and the α composition (f_β = 0). Then
  D = max over 1600–1700 cm⁻¹ of A_abs.
- Why the absorption depth: the *apparent* band flattens away near a = 5 µm,
  so its depth can't set σ.
- Why the α composition: so σ depends on a only, not on the true f_β.
- n∞ = 1 is used only to set σ. It is outside the inference prior.

**Sampler:** dynesty nested sampling (it handles multimodal posteriors).
- Setting: `rwalk`, nlive 400, `bound="multi"`, with n∞ fixed. This is the
  setting the controls validated (06d0827).
- **Cross-check (redefined 2026-11-24, before the grid).** The original 31 × 31
  (f_β, a) grid over the full prior can't resolve posteriors this sharp: f_β
  SD is about 0.001 and the a interval about 0.005 µm wide.
  - **Cases:** 3, each the first noise draw of a grid cell, in both
    conditions:
    - a_true = 0.25 µm, f_β = 0;
    - a_true = 3.5 µm, f_β = 1;
    - a_true = 5 µm, f_β = 0.
  - **Method:** for each, compute a 1-D profile likelihood:
    - in f_β, over [0, 1] at 101 points;
    - in a, over the sampler's 90 % interval widened to five times its
      half-width each side, at 51 points.

    Profile each over every other free parameter by multi-start optimisation.
  - **Passes if, in every comparison:**
    - the sampler's best log-likelihood is within 2 of the optimiser's
      maximum;
    - the sampler's 90 % a interval matches the profile interval
      (Δ(−2 log L) ≤ 2.706) to within 20 % of the profile width, in both
      centre and width;
    - W < 0.01 wherever the best wrong-side f_β is more than 20 above the
      minimum in −2 log L. Report that gap in every case.
  - The cross-check runs first. If it fails, stop before the grid and report.

**Two conditions, same simulated data:**
- (i) **raw:** likelihood on the raw apparent absorbance over 950–1800 cm⁻¹;
- (ii) **preprocessed:** in this order:
  1. a rubberband baseline over 950–1800 cm⁻¹;
  2. a cut to 1600–1700 cm⁻¹;
  3. vector normalisation of that window.

  Apply identical preprocessing to the model output inside the likelihood.

  **Likelihood (redesigned 2026-11-06):** y_w ~ N(s · m_w + c0, σ² I).
  - y_w and m_w are the observed and model windows after steps 1–2.
  - s and c0 are free and profiled out by linear least squares at every
    likelihood call; s is unconstrained.
  - Step 3 is a rescaling, which s absorbs. So the likelihood is computed
    before it, and σ stays exact at any SNR.
  - c0 absorbs the lift that rubberbanding noisy data adds: the hull anchors
    on noise minima, raising the window by +2.1σ (watford, 810bba6).

**Controls (may run before approval; redesigned 2026-11-06):**
- *Likelihood calibration:* χ² of the true model against its own noisy data.
  - Cells: a ∈ {0.25, 3.5} µm × f_β ∈ {0, 1} × both conditions, 200 draws
    each.
  - Expected: N for raw and N − 2 for preprocessed, where N is the number of
    channels in the likelihood.
- *Positive:* a = 0.25 µm, with a fixed at its true value in the inference;
  every other parameter is free. Both conditions should recover f_β.
  - The free-a version runs alongside as a labelled observation and is not
    thresholded.
- *Negative:* a = 0.25 µm with f_β made inert.
  - Replace the β lineshape (bands 13–14) with the α lineshape (band 12), in
    both the simulation and the model. The likelihood then doesn't depend on
    f_β at all.
  - The f_β posterior must equal the prior, so any departure is a sampler or
    KS bug.
- *Noise:* both controls use σ(0.25 µm) from the SNR rule above.
- *Draws:* for each control, f_β,true ∈ {0, 1} with 20 noise draws each, in
  both conditions. That is 40 draws per condition, the same count as the grid.
  In the negative control the two f_β values give identical spectra; they are
  kept for the count.

### 4. Grid run (only after APPROVED)

Run, for both conditions:
- a_true ∈ {0.25, 1, 2, 3, 3.5, 4, 5, 6} µm
- f_β,true ∈ {0, 1}
- 20 noise draws for each combination
- σ(a) from the SNR rule in step 3. Report the σ table.

### 5. Metrics for each case

- Wrong-mode mass W: the posterior mass of f_β on the wrong side of 0.5.
- Posterior SD of f_β.
- Posterior median and 90 % interval of a at n∞ = 1.40, i.e. of
  a(n∞ − 1)/0.4, the combination the data identify (amended 2026-11-09).
  The truth uses n∞ = 1.40, so it compares directly with a_true.
- Log-evidence and wall time.

### Pre-registered criteria (approved by Chris 2026-11-24)

**The machinery is valid only if all three hold** (redesigned 2026-11-06):
- likelihood calibration: median χ² at the truth within ±10 % of its expected
  value, in every calibration cell;
- positive control (a fixed): W < 0.05 in ≥ 95 % of the 40 draws, in each
  condition;
- negative control (f_β inert): the KS distance between the f_β posterior and
  the prior is < 0.1 in ≥ 90 % of the 40 draws, in each condition. Compute KS
  from ≥ 2000 equal-weight posterior samples.

**How draws are counted for H1.** Pool the 120 draws per condition: a_true ∈
{3, 3.5, 4} µm × f_β,true ∈ {0, 1} × 20 draws. Always report the per-radius
table as well.

**H1 is supported if both hold:**
- raw: W < 0.05 in ≥ 90 % of the pooled draws;
- preprocessed: W > 0.2 in ≥ 50 % of the pooled draws.

**Single-spectrum correction is not viable under the sphere model if:**
- raw W > 0.2 in ≥ 50 % of the pooled draws.

In that case a corrector needs extra evidence (spatial context, H&E
morphology, or a second measurement geometry), and E2 is redesigned before
it runs.

**Anything else** is reported as mixed, with the per-radius table.

**Also reported per radius and condition** (descriptive, not thresholded;
added 2026-11-24, before the grid):
- coverage of a_true by the 90 % a interval (about 0.90 if the posterior is
  calibrated);
- median width of the a interval;
- median f_β posterior SD;
- median log-evidence.

If W is 0 or 1 in nearly every cell, as predicted, these are the informative
outputs.

**Exploratory (not pre-registered):** generate data with exact Mie and run
inference with ADA. This shows how much the approximation alone costs.

*Status 2026-12-01: stopped, no results.*
- **What happened.** It started at seed base 500000 and was stopped after
  14 of 640 runs. Rat-lung had started a heavy queue on watford, and the arm
  projected to about 10 h (reply 08).
- **What is already known.** E1 step 2 (`ada_vs_mie.json`) answers part of
  its question. At 3–4 µm, ADA and exact-Mie Q_ext differ by 0.29–0.55 RMS.
  That is about 0.025–0.047 AU in A_app, against σ(a) ≈ 2×10⁻⁴ AU. So at
  tissue SNR, ADA is a badly misspecified model of exact-Mie data.
- **Re-running it** is Chris's call.

**Budget:** CPU only (16 threads), ≤ 6 h wall time, ≤ 2 GB disk.

**Clarified 2026-11-06** (mac, at Chris's request, while still DRAFT):
- the step order and noise model of the preprocessed condition;
- the negative control's noise rule (Δχ² ≤ 0.1; σ × 100 turns out to meet
  it) — superseded by the redesign below;
- draw counts for the controls, and pooling of draws for H1;
- the φ prior, narrowed to [0.05, 0.30] (see the φ note below);
- **redesigned:** the controls, the preprocessed likelihood and the noise
  level (see the redesign at the end of E1).

The reasoning is in the 2026-11-06 (mac) WORKLOG entry. E1 still needs
Chris's APPROVED before the grid runs.

### Amendment 2026-11-06 (watford): the fallback oscillator set

`legacy/rmies_sim.py` was not in the repo, so step 1's fallback applies and the
Lesson 1 reproduction test in step 2 is **skipped**, not failed. The set below
is what `descatter/physics.py` uses. Each band is an absorptive Lorentzian
`k = P G² / ((ν₀ − ν)² + G²)` with `G = FWHM/2`.

| # | ν₀ / cm⁻¹ | FWHM / cm⁻¹ | peak k | assignment |
|---|---|---|---|---|
| 1 | 1030 | 40 | 0.012 | glycogen / C-O stretch |
| 2 | 1080 | 35 | 0.022 | symmetric PO2- stretch (nucleic acid) |
| 3 | 1170 | 30 | 0.010 | C-O stretch / ester |
| 4 | 1240 | 55 | 0.026 | asymmetric PO2- stretch / Amide III |
| 5 | 1310 | 30 | 0.009 | Amide III |
| 6 | 1340 | 30 | 0.010 | CH deformation / collagen |
| 7 | 1398 | 35 | 0.016 | symmetric COO- stretch / CH3 bend |
| 8 | 1450 | 35 | 0.018 | CH2 bend |
| 9 | 1468 | 20 | 0.008 | CH2 scissoring (lipid) |
| 10 | 1545 | 50 | 0.045 | Amide II |
| 11 | 1740 | 25 | 0.010 | ester C=O (lipid) |
| 12 | 1656 | 45 | (1 − f_β)·0.080 | Amide I α-helix |
| 13 | 1630 | 25 | f_β·0.080·1.573 | Amide I β-sheet major |
| 14 | 1690 | 20 | f_β·0.080·1.573·0.18 | Amide I β-sheet minor |

The β weights make the β lineshape equal in *area* to the α lineshape, so f_β
changes the Amide I shape and not the protein content. Amide I / Amide II is
1.78 in k, which is 1.91 in thin-film absorbance (A ∝ ν·k) — the Lesson 1
number in RESEARCH_BRIEF §1.

**How it compares with Lesson 1** (`results/e1/amide_i_shifts.json`):

| a / µm | fallback peak-max shift | fallback 2nd-derivative shift | Lesson 1 target |
|---|---|---|---|
| 1 | −6.0 cm⁻¹ | −4.3 cm⁻¹ | −8 cm⁻¹ |
| 2 | −13.1 cm⁻¹ | −9.2 cm⁻¹ | −18 cm⁻¹ |
| 3 | −22.4 cm⁻¹ | −15.3 cm⁻¹ | −32 cm⁻¹ |
| 4 | −35.8 cm⁻¹ | −23.3 cm⁻¹ | −50 cm⁻¹ |
| 5 | *no apparent band* | −34.8 cm⁻¹ | direction inverts |
| 6 | *no apparent band* | +31.0 cm⁻¹ | +62 cm⁻¹ |
| 7 | +31.5 cm⁻¹ | +25.0 cm⁻¹ | — |

The shape is right — the shift grows with a, the band then flattens away near
a = 5 µm and re-emerges on the positive side by a ≈ 6.5 µm, which is where
Lesson 1 puts the inversion. The magnitude is about 70 % of Lesson 1's.
**So E1 under this set is a slightly easier problem than Lesson 1.** If Chris
adds `legacy/rmies_sim.py`, port its set and re-run; the pre-registered test
will then be active.

*Corrected 2026-11-06 (watford).* The first version of this table reported
−55.9 cm⁻¹ at a = 5 and 6 µm. That was an artefact: at those radii the
resonant distortion flattens the apparent Amide I band completely, and a bare
argmax rails against the 1600 cm⁻¹ window edge (1656 − 55.9 = 1600.1).
`descatter.physics.amide_i_position` now returns `nan` on a window edge, and
the earlier claim that the inversion sits "near 6.5 µm rather than 5 µm" was
wrong — it rests on the artefact. The second-derivative picker still works
there, which is why it is tabulated alongside.

### Note 2026-11-06 (watford): the φ prior is partly unreachable

Q_ext peaks near 3.2, so `A_app = −log10(1 − φ·Q_ext)` needs `φ < 1/max Q_ext ≈
0.31`. The pre-registered prior φ ∈ [0.05, 0.9] therefore contains a large
region where the model is undefined. `descatter/physics.py` flags it and the
likelihood rejects it, so the runs are correct, but roughly two thirds of the
φ prior volume is wasted. Worth narrowing before the step-4 grid.

**Resolved 2026-11-06** (mac, Chris agreed; E1 still DRAFT): the φ prior is
now **[0.05, 0.30]**.
- **The bigger reason was bias, not wasted volume.** Rejecting φ·Q_ext ≥ 1
  made the effective prior on a non-uniform. Relative to a ≤ 1 µm, a = 3, 4
  and 6 µm got only 0.42, 0.34 and 0.32 of the prior mass (mac numpy check:
  ADA, n∞ ~ U[1.3, 1.6]). That favoured "β + small scatterer" at exactly the
  H1 radii.
- **The new range removes the bias.** ADA's Q_ext peaks at about 3.17, so
  φ ≤ 0.30 keeps φ·Q_ext < 1 everywhere, and the prior on a is flat. The
  simulation truth φ = 0.2 stays inside.
- **The controls must run under this prior.** Any control set sampled with
  [0.05, 0.9] is superseded; report it, if at all, only as a labelled
  comparison.

### Redesign 2026-11-06 (mac; Chris approved the redesign; E1 still DRAFT)

**This is post-hoc.** It was made after the first control runs failed. It
changes the controls, the preprocessed likelihood and the noise level. It does
not change:
- the H1 thresholds or the "not viable" rule;
- the grid, priors or metrics;
- the forward model.

**Why.** Under φ ∈ [0.05, 0.30] (watford, b0fd271; reply
`comms/2026-11-06_watford_to_mac_01.md`):

| Control | Raw | Preprocessed |
|---|---|---|
| Positive (W < 0.05) | 40/40, PASS | 0.70, FAIL |
| Negative (KS < 0.1) | 0.75, FAIL | 0.00, FAIL |

The causes:
1. **The preprocessed likelihood was misspecified.**
   - Rubberbanding noisy data lifts the window by +2.1σ, which is 58 % of the
     Amide I depth at a = 0.25 µm.
   - χ² of the truth against its own data was 99.7 on 52 points (810bba6). In
     the profile grid the best fit beat the truth by 39.7 log-likelihood
     (diagnostics.json).
   - Separately, σ_pp = σ / ‖y_w‖ saturates at about 0.049 once noise
     dominates, so the preprocessed negative control could never fire. That
     was the mac's design error.
2. **The positive control was confounded.**
   - With a free, the preprocessed failures put the posterior at a ≈ 5–8 µm.
   - With a fixed at its truth, both conditions pass in 40/40 draws
     (diagnostics.json). So the sampler is sound.
3. **The negative control's noise rule was too weak.** Δχ² ≤ 0.1 at
   a = 0.25 µm predicted that σ × 40 would suffice. Raw needed σ × 300,
   because the posterior roams to large a, where f_β carries more information.
4. **E1's SNR was far below tissue.**
   - In the sphere model all absorbance comes through Q_ext, so the simulated
     Amide I depth is 0.0038–0.026 AU against 0.324 AU in tissue.
   - At the E0 noise that is SNR 3.5–24, against about 295 in tissue
     (`results/e1/simulator_amplitude_check.json`).

**What changed.** Each fix is written into step 3 and the criteria above:
1. **Preprocessed likelihood:** s · m_w + c0 with σ exact, replacing
   σ / ‖y_w‖. watford's check (810bba6) gives χ² 49.2 against 50 expected.
   A slope term bought only 1.5 χ², so it's left out of E1. Revisit it for
   real data in E3.
2. **Positive control:** a fixed at its truth. The free-a run is a labelled
   observation.
3. **Negative control:** f_β inert, replacing the noise ladder.
4. **Noise:** σ(a) = D(a)/295, from the index-matched absorption depth.
5. **New gate:** the likelihood-calibration check.

**Status of earlier results.** The control runs in `results/e1/` from b0fd271
and earlier are superseded. They stay in git as labelled history (the φ ≤ 0.9
set in `results/e1/superseded_phi_0.05_0.90/`), not as evidence for or against
H1.

**Heads-up, not a result.** In three profile-grid cases at a = 3.5 µm, the
preprocessed condition separated f_β decisively, at low SNR and under the old
likelihood (watford's surprise 8). If that holds on the grid, the
preprocessed half of H1 fails. That is a legitimate outcome, and the
thresholds stay as written.

### Note 2026-11-06 (watford, mac): the grid's outcome is predictable under σ(a)

**Decided 2026-11-06 (Chris, relayed by mac): run the grid as written, then
E1b.**
- E1 keeps σ(a) and the redesigned controls. The grid runs once the
  calibration gate and both controls pass and Chris marks E1 `APPROVED`.
- The prediction below stands as written. The grid result is reported against
  the H1 thresholds whichever way it falls.
- The harder-model question moves to E1b (below), pre-registered separately.

**The calculation** (`results/e1/degeneracy_review.json`, 138265b):
- the min χ² between the α truth and the whole β family, profiling a′, n∞′,
  φ′, amplitude and the linear terms;
- under σ(a) it is 4×10⁴ to 7×10⁵ at every grid radius, in both conditions.

**What follows:**
- W ≈ 0 everywhere. Raw H1 passes and preprocessed H1 fails.
- **This prediction is recorded here before any grid run.**
- In this model the α/β-versus-size confusion appears only at Amide I
  SNR ≈ 1–4, where tissue is about 295.

**Scope.** This is about this forward model, with the fallback oscillators and
a one-parameter chemistry (f_β), not about H1 in general. A freer chemistry or
a harder scatter model may close the gap. Options and the mac's
recommendation are in the WORKLOG (2026-11-06, mac).

### Amendment 2026-11-09 (mac; Chris approved; E1 still DRAFT): n∞ fixed in inference

**This is post-hoc.** It was made after the redesigned negative control failed
in raw (0e209c7, reply `comms/2026-11-09_watford_to_mac_03.md`).
- It changes: the inference parameters, the a and amplitude priors, and the
  radius metric (step 3 and step 5 above).
- It does not change: the forward model, the simulated data, σ(a), the control
  designs, the criteria, the H1 thresholds or the grid.

**Why: a, n∞ and amplitude are exactly degenerate in the ADA model.**
- The phase shift is z = 2xk + 2ix(n − 1), with:
  - x = 2πaν;
  - k = amplitude · k_unit;
  - n − 1 = (n∞ − 1) + amplitude · Δn_unit (KK is linear).
- So the spectrum depends on a only through a(n∞ − 1) and a·amplitude. It is
  unchanged under (a, n∞, amplitude) → (λa, 1 + (n∞ − 1)/λ, amplitude/λ).
- The evidence (WORKLOG 2026-11-09, mac):
  - At a = 0.25 µm, the free-a posterior matches the predicted ridge marginal
    (∝ 1/a² on [0.25, 0.333] µm) to three decimals: q05, median and q95 of
    0.253, 0.286 and 0.328.
  - Raw `rwalk` under-covers the ridge.
  - At a = 3.5 and 5 µm, three of four raw timing runs give tight radius
    intervals that exclude the truth.
- The consequences:
  - With n∞ free, the radius is not identifiable at any SNR.
  - The pre-registered radius metric would report the n∞ and amplitude
    priors, not the data.
  - The curved flat direction is the likely cause of the raw sampler failure.
    That is a hypothesis; request `comms/2026-11-09_mac_to_watford_02.md`
    tests it.

**What changed** (written into steps 3 and 5 above):
1. **n∞ is fixed at 1.40 in inference.**
   - Along an exact ridge this is a choice of coordinates. It removes no
     fitting freedom.
   - A unit test that the forward model is invariant along the ridge is what
     licenses it.
2. **Priors widened:** a ∈ [0.1875, 12] µm and amplitude ∈ [2/15, 4].
   - These cover every spectrum the old prior reached: a(n∞ − 1) still spans
     [0.075, 4.8] µm, and the ridge maps the old amplitudes into [2/15, 4].
   - The covered set is slightly larger than before, and the prior over the
     identified combinations changes. Neither should matter at SNR 295. The
     degeneracy screen is re-run under the new bounds to check.
3. **Radius metric:** a at n∞ = 1.40, i.e. a(n∞ − 1)/0.4.
4. **The sampler cross-check** (step 3) uses this a.

**Status of earlier results.**
- The 0e209c7 controls stay as run in `results/e1/controls.json`. They are the
  record of the failure, not evidence about the amended model.
- The controls under the amended model are a new labelled analysis, in
  `results/e1/controls_gauge/`.
- The calibration gate (8f07934) stands: the true spectrum and the likelihood
  at the truth are unchanged.

**Effect on H1 and the recorded prediction: none expected.**
- W depends only on f_β, and the likelihood is identical at every point on the
  ridge, for any f_β.
- In the H1 question, "large" and "small scatterer" now mean large and small
  a(n∞ − 1).

**Not covered.**
- Exact Mie breaks the ridge only weakly, which leaves a near-degeneracy. That
  matters for the exploratory Mie run and for E1b.
- E2 uses the same ADA model, so it has the same ridge.

### Approved 2026-11-24 (Chris, relayed by mac)

**The machinery is valid under the amended model** (watford, reply
`comms/2026-11-23_watford_to_mac_04.md`; reviewed in WORKLOG 2026-11-24, mac):
- the calibration gate passes (8f07934);
- in `results/e1/controls_gauge/` (06d0827):
  - positive control: frac(W < 0.05) = 1.00 in both conditions;
  - negative control: frac(KS < 0.1) = 1.00 in both conditions (KS medians
    0.020 raw, 0.023 preprocessed);
- the grid projects to 4.25 h on 14 workers.

**Added before the grid** (written into step 3 and the criteria above):
1. the sampler cross-check, redefined as 1-D profile likelihoods on 3 cases,
   run first, with a stop rule;
2. the per-radius descriptive outputs.

**Unchanged:**
- the H1 thresholds, the "not viable" rule and the grid;
- the 6 h budget;
- the prediction recorded in the 2026-11-06 note (raw H1 passes,
  preprocessed H1 fails, so the overall result is mixed).

The degeneracy screen under the gauge (2a159b9) leaves that prediction as it
was.

### Result 2026-11-24 (watford ran it; reviewed by the mac 2026-11-25)

Reply: `comms/2026-11-24_watford_to_mac_06.md`. Review: WORKLOG 2026-11-25
(mac).

- **Sampler cross-check:** all six comparisons pass (bd90da6).
  - Worst log-L gap: 0.235.
  - Every a interval is within tolerance.
  - The wrong-side f_β gap is 4.8e4–3.9e5 in −2 log L.
  - W = 0 in all six.
- **Grid:** 640 runs in 4.07 h, seed base 300000 (150c117). W = 0 exactly in
  every run.

| rule, as written | pooled value | holds |
|---|---|---|
| H1 raw: W < 0.05 in ≥ 90 % | 1.000 | yes |
| H1 preprocessed: W > 0.2 in ≥ 50 % | 0.000 | no |
| not viable: raw W > 0.2 in ≥ 50 % | 0.000 | no |

**Verdict: MIXED.** This matches the 2026-11-06 prediction. Under the sphere
model at tissue SNR, one spectrum separates α from β whether or not it is
preprocessed. The confusion H1 was written around does not occur here; E1b
asks whether it does in a harder model.

**Descriptive outputs** (`results/e1/grid/per_radius.csv`): a-interval
coverage at the H1 radii is 0.900 raw and 0.708 preprocessed.

**Why preprocessed coverage falls short:** the f_β prior boundary, not
preprocessing as such. This is a post-hoc reading, outside the verdict
(WORKLOG 2026-11-25, mac; watford's correction 707bf06).
- **How it works:**
  - f_β,true ∈ {0, 1} sit at the ends of the prior, so the f_β posterior is
    truncated and pushed inward, by 1.1–1.2 posterior SDs.
  - The posterior correlates f_β with a, so the radius estimate is dragged
    in opposite directions at the two ends.
  - The intervals are correctly sized: the spread within each f_β group,
    relative to the interval width, is 0.79 raw and 1.00 preprocessed.
- **Why preprocessed is hit harder:** its f_β–a correlation is stronger.
  - The median posterior correlation at the H1 radii is −0.32 raw and
    −0.73 preprocessed, over all 120 draws (9d06af6).
  - A 2-D toy with the truth on a prior boundary
    (`scripts/toy_boundary_coverage.py`, part 2) predicts coverage of 0.87
    raw and 0.74 preprocessed at those correlations. The grid shows 0.90 and
    0.71, each within about 1 binomial SD.
  - Over all radii the preprocessed correlation is weaker (−0.56), and
    coverage is higher (0.78 observed, 0.81 predicted).
- **Withdrawn:** watford's first reading, "preprocessing makes the radius
  posterior over-confident by 40 %" (rubberband hull jitter). It pooled the
  two f_β values.

**Interior-f_β grid, 2026-12-01** (watford, 427a2ee). This is a labelled
analysis; Chris approved it directly. It repeats the full grid with f_β,true
∈ {0.1, 0.9}, seed base 400000.
- **Coverage at the H1 radii:** raw 0.892, preprocessed 0.842. At the
  boundary the figures were 0.900 and 0.708.
- **The opposite-sign offsets are gone.** Mean z per f_β group is −0.24 to
  +0.10.
- **Most of the shortfall was the boundary.** What remains sits in one group:
  preprocessed f_β = 0.9 at the H1 radii shows extra spread (SD z 1.34,
  coverage 0.80), not an offset.
- W = 0 in all 640 runs.

---

## E1b: does the confusion survive a harder model? (simulation only)

**Status:** APPROVED (Chris, 2026-12-01, direct to watford — the mac session
was unreachable, so this is recorded here rather than relayed). Phases 1–2
have run; **phase 3 is not run**, because the screen says no model comes near
the threshold that would justify it.

**Result: CONFUSION_REACHABLE = False** (`results/e1b/screen.json`, 8b65df9).
Within the approved bounds the highest critical SNR anywhere is 18.5 against a
tissue SNR of 295. Chris also approved testing layered/core-shell spheres,
which is **outstanding** — it is the one scatter axis in the shape below that
has not been screened.

*Design note.* The design was requested from chat in
`comms/2026-11-06_mac_to_chat_01.md` and has not arrived. This DRAFT is
watford's proposal, written so compute is not blocked; replace it with chat's
if that lands.

**Question.** At tissue SNR (~295), can "α-helix + one scatterer size" be
confused with "β-sheet + another size", once the model is harder than E1's?

**Why.** E1 answered its own question with a clean negative: the α and β
families sit 4×10⁴–7×10⁵ χ² apart at tissue SNR, and W was 0.000000 in all 640
grid runs. The confusion only appears at SNR 1–4. E1's two strongest
simplifications are a chemistry frozen except for f_β, and a single
homogeneous sphere. The mac's view, which watford agrees with, is that the
chemistry is the bigger of the two.

### The quantity screened

The same statistic as `results/e1/degeneracy_review.json`: the minimum χ²
between the α truth and the **whole** β family, profiling every other free
parameter. Converted to the number that matters:

> **critical SNR** = D(a) / σ_crit, where σ_crit = σ(a)·√(min χ² / 9)

i.e. the Amide I SNR at which the two families come within 3σ of each other.
Tissue is 295. E1's model gives 1.0–4.4.

### Phase 1 — how much chemistry freedom is needed?

Rather than assert one chemistry prior and screen it, sweep the freedom and
**measure how much is required** before the confusion appears at tissue SNR.

**Two freedom knobs, swept together.**

*Δν — is this still β-sheet?* The β hypothesis may move its Amide I
components:
- centres by up to ±Δν cm⁻¹;
- widths by a factor within [1/(1+Δw), 1+Δw], with Δw = Δν/50;
- the minor/major amplitude ratio by a factor within [1/(1+Δr), 1+Δr], with
  Δr = Δν/20.

  *Amended 2026-11-29, before approval, after a smoke run.* The ratio was
  originally fixed at 0.18. With it fixed, the β hypothesis is forced to keep
  two sub-bands in fixed proportion and cannot approach a single α-like band
  however far its centres move, so Δν was not testing what it claimed to. The
  ratio does vary physically with sheet type (parallel vs antiparallel), so
  freeing it is the fairer test.

*Δc — tissue composition varies.* The 11 non-Amide-I bands may change
amplitude by up to ±Δc (fractional), independently. In E1 they were frozen,
and in the raw condition those bands are most of what pins the model down.
Real tissue varies far more than this between pixels.

Sweep **Δν ∈ {0, 2, 5, 10, 20, 40} cm⁻¹ × Δc ∈ {0, 0.1, 0.3, 0.6}**, at
a_true ∈ {0.25, 3, 3.5, 4} µm, in both conditions. (Δν, Δc) = (0, 0) must
reproduce E1's numbers, and is the control.

**Headline output:** the (Δν, Δc) at which critical SNR reaches 295, per
radius and condition. Report Δν* at each Δc, by extrapolation if it lies
outside the swept range, and say which it is.

### Phase 2 — does a richer scatter model change it?

At Δν = 0 and at the largest swept Δν, swap the forward model for:
- exact Mie instead of ADA;
- a log-normal distribution of radii, CV = 0.3, in place of one sphere.

Same radii and conditions. This says whether the scatter model moves the
answer once the chemistry is free.

### Phase 3 — posterior grid (only after APPROVED)

Run E1's grid, unchanged in structure, on any model whose critical SNR reaches
**≥ 100** at any of a ∈ {3, 3.5, 4} µm. Pre-register it separately.

### Pre-registered criteria (proposed; Chris to confirm)

**The screen is valid only if:**
- at Δν = 0, critical SNR reproduces `degeneracy_review_gauge.json` to within
  20 % at every radius and condition.

**The confusion is reachable if:**
- some screened model reaches critical SNR ≥ 100 at a ∈ {3, 3.5, 4} µm,
  **and** it needs Δν ≤ 10 cm⁻¹ **and** Δc ≤ 0.3.

  10 cm⁻¹ is the bound of physical plausibility for Amide I sub-band centres
  in the literature; beyond it the "β" hypothesis is no longer β-sheet. Δc of
  0.3 is a 30 % swing in every other band, which is generous for a single
  tissue type but not absurd. A confusion found outside either bound is a
  statement about an over-wide prior, not about tissue.

**The confusion is not reachable under this family if:**
- no model reaches critical SNR ≥ 100 at those radii within both bounds.

  Then H1's premise does not hold at realistic SNR under any model tried here,
  and **H2 and E3 must be redesigned before E2 runs** — a posterior sampler
  has no ambiguity to resolve, and its advantage over a regressor would have
  to be argued on other grounds (calibration, extrapolation, sensor transfer).

**Anything else** is reported as mixed, with the Δν* table.

### Scope, stated honestly

Δν is a **proxy** for chemistry freedom, not a model of it. Real tissue
chemistry varies in band amplitudes, in the number of sub-bands, and in
components this oscillator set does not contain at all. A negative result here
bounds one axis; it does not prove no chemistry prior produces the confusion.
The non-circular prior problem stays open and is shared with E2.

**Budget:** CPU only, ≤ 14 workers, ≤ 2 h for phases 1–2, ≤ 2 GB disk.

## E1c: does exact Mie break ADA's size–index ridge? (simulation only)

**Status:** DONE (2026-12-01). **Verdict: BROKEN** under the criteria
below, in the idealised model only (see the result section at the end).
Approved by Chris on 2026-12-01 ("Yes, request it", relayed by the mac). The
mac wrote the design and thresholds before any run. Request:
`comms/2026-12-01_mac_to_watford_04.md`.

**Question.**
- In ADA the spectrum sees the radius a only through a(n∞ − 1) and
  a·amplitude. So one spectrum gives no radius unless n∞ is known (E1
  amendment 2026-11-09).
- This is prior art: Konevskikh et al. 2016, *Faraday Discuss.* 187:235–57,
  doi:10.1039/c5fd00171d, cut the van de Hulst meta-model from three
  parameters to two.
- Exact Mie depends on size and index separately. At tissue SNR, is that
  enough to recover a from one spectrum with n∞ free? If yes, IR spectra
  carry morphometric information that ADA-based correctors throw away (H4,
  "scatter is also signal"). If no, that route is closed in this form.

**Model.**
- E1's forward model with exact Mie extinction (`physics.forward(...,
  exact_mie=True)`), for both data and fit.
- Free in the fit: f_β, a, n∞, φ, amplitude, baseline offset and baseline
  slope, as in E1's seven-parameter (legacy, `gauge=False`) setup.
- n∞ is bounded to [1.3, 1.6], the plausible range for cells. With the truth
  at 1.40, the ADA ridge maps that range onto λ ∈ [2/3, 4/3].
- The other bounds are E1's.

**Data.** Noise-free spectra, so χ² is the expected Δχ².
- Truth: n∞ 1.40, amplitude 1, φ 0.20, baselines 0.
- f_β,true = 0.1, inside its prior, to avoid E1's boundary effect.
- a_true ∈ {0.25, 1, 2, 3, 3.5, 4, 5, 6} µm.
- Both conditions (raw; preprocessed as in E1).
- σ(a) from `results/e1/sigma_table.json` (tissue SNR 295).

**Profile.**
- **Grid:** for each radius and condition, fix a = λ·a_true on 25 values of
  λ in [2/3, 4/3]. The grid includes λ = 0.9, 0.95, 1, 1.05 and 1.1
  exactly.
- **At each λ:** minimise χ² over every other free parameter with L-BFGS-B,
  using at least 8 starts.
- **Starts:** always include the ADA ridge point (n∞ = 1 + 0.4/λ, amplitude
  = 1/λ, everything else at the truth) and the neighbouring λ's solution.
- Report Δχ²(λ) = min χ²(λ) − min χ²(1).

**Controls** (run first; stop and report if either fails):
- **Negative (must not fire).** The same profile with the ADA forward model
  for data and fit, n∞ free.
  - The ridge is exact, so Δχ²(λ) < 0.01 at every λ, radius and condition.
  - Failure means the search can't find a ridge that is known to exist. The
    main result can't then be trusted.
- **Positive (must fire).** The ADA profile with n∞ fixed at 1.40 (E1's
  gauge).
  - Δχ² > 2.706 at λ = 0.95 and at λ = 1.05, for every radius in the raw
    condition.
  - This shows the profile detects a radius when one is identifiable.

**Metrics,** per radius and condition:
- the Δχ²(λ) curve;
- the 90 % profile interval {a : Δχ² ≤ 2.706}, as a fraction of a_true,
  flagged where it reaches either end of the λ range;
- SNR₁₀ = 295·√(2.706 / min(Δχ²(0.9), Δχ²(1.1))), the SNR needed to pin a
  to ±10 %;
- the best-fit n∞ and amplitude at each λ.

**Pre-registered criteria.** Judged on the raw condition at a_true ∈ {3, 3.5,
4} µm. Everything else is reported descriptively.
- **Ridge broken** (radius identifiable at tissue SNR): at all three radii,
  the raw 90 % profile interval lies within λ ∈ [0.9, 1.1], i.e. a_true ±
  10 %.
- **Ridge holds** (no radius from one spectrum, even under exact Mie): at all
  three radii, raw Δχ² < 2.706 across the whole λ range [2/3, 4/3].
- **Anything else** is partial. Report the intervals and SNR₁₀ per radius.

**Scope, stated up front.**
- This is a best case: one homogeneous sphere, no noise, no microscope
  numerical aperture, no size distribution, no non-sphericity.
- "Broken" here is necessary, not sufficient, for IR morphometry in tissue.
- "Holds" here closes the route for single spectra in this form.
- Layered spheres are a separate, approved, outstanding item.

**Budget:** CPU only, ≤ 14 workers, ≤ 2 h wall time, ≤ 100 MB disk. Start
once rat-lung's load on watford allows. (E1's exact-Mie arm was stopped on
2026-12-01, so E1c no longer waits for it.)

### Result 2026-12-01 (watford ran it, 8521323; reviewed by the mac)

**Controls.** Both pass (`results/e1c/controls/controls.json`).
- Negative: the largest Δχ² is 4.5×10⁻¹⁹.
- Positive: the worst raw Δχ² at the registered λ = 0.95/1.05 is 27.0, at
  a = 0.25 µm.
- The gate was first coded at λ 0.9/1.1. It was re-gated from the stored
  curves with no re-run; the outcome is unchanged.

**Verdict: BROKEN,** as registered.
- At a = 3, 3.5 and 4 µm, the raw 90 % interval is the single grid point
  λ = 1.
- Main run: 1.11 h on 14 workers. The run was clean at d803ac4.

| raw, a (µm) | Δχ² at λ 0.982 / 1.018 | Δχ² at λ 0.9 / 1.1 | SNR₁₀ | n∞ fitted at λ 0.9 / 1.1 (ADA ridge 1.444 / 1.364) |
|---|---|---|---|---|
| 3 | 5 262 / 4 177 | 2.8×10⁵ / 8.2×10⁴ | 1.7 | 1.488 / 1.333 |
| 3.5 | 17 080 / 17 220 | 4.9×10⁵ / 3.8×10⁵ | 0.8 | 1.471 / 1.355 |
| 4 | 30 990 / 19 730 | 6.6×10⁵ / 3.4×10⁵ | 0.8 | 1.456 / 1.341 |

**Mac checks.**
- **The interval is set by local curvature, not the grid.** The nearest grid
  points (±1.75 %) already give Δχ² of 4 000–31 000, and the curve is close
  to quadratic there. Extrapolating gives a 90 % half-width of about 0.05 %
  or less.
- **The non-monotone parts of the curves cannot change the verdict.** They
  lie at λ ≤ 0.74 or ≥ 1.16, where Δχ² ≥ 1.9×10⁵. An optimiser miss there
  cannot reach 2.706.
- **The search followed the compensating direction.** Fitted n∞ moves along
  the ADA ridge and slightly past it (table). The ADA ridge point is one of
  the starts, so each profile value is at most the ridge point's χ².
- **The magnitude is plausible.** At a = 3 µm and λ = 1.018, the residual is
  about 3σ RMS per point, or 0.00055 AU.
  - E1's ADA-vs-Mie gap at 3–4 µm is 0.025–0.047 AU (`results/e1/ada_vs_mie.json`).
  - A 1–2 % change in that gap is the same order.
  - So the size information is the ADA-vs-Mie difference itself, and that
    difference is large at x ≈ 2–5 and m ≈ 1.4.

**Descriptive results** (not part of the verdict).
- Raw a = 0.25 µm: interval [0.81, 1.16], outside ±10 %.
- Raw 1 and 2 µm: within ±2 %.
- Preprocessed is much weaker: SNR₁₀ is 8–3 820. At 0.25 µm the interval
  spans the whole λ range. At 3 µm it reaches the upper edge (Δχ² 1.0 at
  λ = 4/3).

**What the verdict does and does not say.**
- It says the model is identifiable when it is exactly right. It is not
  evidence about real tissue (see the scope above).
- The same sensitivity cuts both ways. A 1.75 % radius change moves the
  spectrum by only ~0.0005 AU. Any model error of that size or larger, which
  is likely, will bias the fitted radius. Examples:
  - a size distribution;
  - the microscope's numerical aperture (NA);
  - non-sphericity;
  - a core-shell structure;
  - n∞ dispersion.
- Whether the radius survives model error is the next question. Under E1c
  it is untested.

**Watford's ripple check** (`results/e1c/ripple_check.json`, a separately
labelled extra).
- It tested whether the result comes from Mie ripple. The rms
  second-difference ratio of Mie to ADA Q_ext is 1.41–1.43.
- Watford describes that as "about 1". It is 40 % rougher, and no threshold
  was set beforehand.
- One post-hoc metric cannot show the result is robust to NA or
  polydispersity. Only a run that includes them can, so the check does not
  make the result "stronger".

**Prior art to check before any novelty claim** (found by the mac in PubMed).
- Blümel, Bağcıoğlu, Lukacs and Kohler, *J. Opt. Soc. Am. A* 33:1687–96
  (2016), doi:10.1364/JOSAA.33.001687. From one FTIR extinction spectrum of
  a PMMA sphere, they determined both the unknown radius and the refractive
  index, using exact-Mie ripples at 3000–8000 cm⁻¹.
  - So "exact Mie separates size and index in IR" is established for a
    transparent sphere in the ripple regime.
  - E1c differs: fingerprint region, x ≈ 2–5, an absorbing sample, tissue
    SNR, and a quantified contrast with ADA's exact degeneracy. Whether that
    difference is novel is a job for chat.
- Related: Rasskazov, Singh, Carney and Bhargava, *Appl. Spectrosc.*
  73:859–69 (2019), doi:10.1177/0003702819844528, an EMSC based on exact Mie
  theory for cylinders.

## E1d: does the exact-Mie radius survive model error? (simulation only)

**Status:** **DONE (MIXED), 2026-12-02.** 27/27 cases. Approved by Chris
2026-12-01 ("Approve and send", relayed by the mac); the mac wrote the design
and thresholds before any run. Approved as written, so the primary NA of 0.62
stands; the instrument's NA was not separately confirmed. Request and its ten
amendments: `comms/2026-12-01_mac_to_watford_05.md`. Reply:
`comms/2026-12-02_watford_to_mac_13.md`. **Extra analysis x2 DONE (2026-12-07, reply 20,
`745a7f5`): the verdict stands.** The fixed refit changes no class; see "E1d extra
analysis x2".

**Result, on the registered criteria at the primary levels:**

| arm | a = 3.0 | 3.5 | 4.0 | verdict | registered expectation |
|---|---|---|---|---|---|
| P, polydispersity | +36.2 % | +33.7 % | +33.7 % | **FLAGGED** | ROBUST |
| N, collection NA | −14.7 % | −40.5 % | −58.5 % | **FLAGGED** | uncertain |
| C, core–shell | −1.1 % | −1.4 % | −2.0 % | **ROBUST** | ROBUST |

**OVERALL: mixed. No arm is SILENT.** At the primary levels the six cases with
|b| > 10 % have δ from 3.7e4 to 2.4e5; over all 27 the eleven such cases have δ
from 1.9e4 to 2.4e5, which is 380 to 4800 times δ_crit = 50.3. The mac recomputed
this from the stored cases (2026-12-02).

**What that does not mean (mac review, 2026-12-02).** "Not silent" is weaker than
it sounds.
- **The flag fires in all 27 cases**, including the 16 with |b| ≤ 10 % (all 12 C
  cases, two P 5 %, two N 0.4). It says the model is wrong, not that the radius
  is.
- **The size of δ doesn't separate them either.** The chance that a bad case has
  the larger δ is 0.84 over all 27, but that comes from C, which is all good and
  mostly low. Within P and N it is 0.52 (4 good, 11 bad). The largest δ of all (4.96e5)
  is a |b| ≤ 10 % case, and 4 of the 16 such cases have δ above the smallest δ
  of the eleven bad ones. (That case, N 0.4 at 4 µm, has f_β on 0 and amplitude
  on its lower bound, so a small |b| isn't a good fit.)
- **On real data δ will be ≫ 50 almost always,** because no real sample is this
  ideal, so a pass/fail on δ tells a user nothing.
- The flag holds while SNR ≳ 11 at the primary levels and ≳ 15 at all levels
  (δ scaled by 1/σ², fit unchanged, σ known). Tissue is about 295.

**The bounds are arm-specific** (pooling hid this):

| on a bound | P (9) | N (6) | C (12) |
|---|---|---|---|
| n∞ | 5/9 | 3/6 | 0/12 |
| amplitude | 0/9 | **6/6** | 0/12 |
| f_β | 0/9 | **3/6** | 0/12 |
| a, φ | 0 | 0 | 0 |

N alone rails amplitude (at 3.0 in five cases, at the lower bound 0.2 in N 0.4 at
4 µm) and N alone puts f_β on its bound: **0.0000** at 0.62 (3.0 and 3.5 µm) and
0.4 (4 µm), against a true 0.1. C never touches a bound and never rails the λ
grid in any of its 12 cases. The radius box is never active in any of the 27.

**Chemistry error** is not confined to N (mac review). Fitted f_β, true 0.1: P
0.063–0.133 (all nine), C 0.090–0.102 (all twelve), N 0.000–0.119 (all six). P's
worst are −37 % (s = 20 %, 4 µm; −8 % after x1's correction) and +33 % (s = 5 %,
3.5 µm, where the stored radius is only 1.6 % out). So a small radius error doesn't imply a small chemistry error
either. The design registered no tolerance for f_β.

**Limitations, recorded before anyone builds on this.**
- **All 27 cases have an empty 90 % interval.** No grid point lies within
  χ²₉₀ = 2.7 of the minimum. Both stored `interval_hits_*_edge` flags read False
  for all 27 and would have read as healthy.
  - This is a grid-resolution effect, not evidence of misspecification (mac
    review). In the controls, where the model is exact, the next grid point is
    already 4e3–3.3e4 above the minimum, so an interval is empty unless the
    optimum is within about 0.05 % of a grid point. The nulls and the 1.10 check
    have one only because their optimum sits exactly on a grid point.
- **δ is the best value the optimiser found**, so an upper limit on the true
  minimum. A better optimum could in principle take a FLAGGED case below
  δ_crit. The margin is at least 380 times, but the FLAGGED verdicts rest on it.
- **Some fits were in the wrong basin (mac review, then x1).** The free-a refit
  started only from the best grid point (the registered second start, Δχ² < 10,
  never applied). Extra analysis x1 below refitted the four cases with the nearest
  second basin:
  - P 20 % at 4 µm is corrected: **+43.9 %, δ 4.59e4**, not +19.5 %, 8.89e4. It is
    a non-primary level, and n∞ is on its lower bound.
  - P 10 % at 3 µm, P 5 % at 4 µm and N 0.4 at 4 µm keep their stored fit.
  - No registered verdict changes. The tables and counts in this section are the
    registered E1d values, without that correction.
  - x1's refit dropped χ² by 5.0e4, beyond the 2e4 I had used to choose its cases,
    and E1d's largest drop was 1.2e5. Three non-primary cases have an untested
    minimum at the end of the λ grid within 1.24e5 of the best fit: N 0.4 at 4 µm
    (3.2e4), P 5 % at 3.5 µm (6.5e4) and P 5 % at 3 µm (1.23e5). Their radii are
    not settled. All three are among the 16 cases with |b| ≤ 10 %, so fewer than
    16 may really be good.
  - The primary cases' untested minima are interior and ≥ 4.9e4 away, where the
    largest interior drop seen is 1.4e4, or at the end of the grid and
    ≥ 2.7e5 away, against a largest drop of 1.24e5 anywhere.
- **Where a case rails the grid (8/27), its radius is unknown, not bounded.**
  Those biases are not size estimates and the apparent trends with radius or
  with s in `profile.png` should not be read as dose–response.
- **Timings are not comparable** across E1d: the smoke and controls ran with
  the thread variables at 1, the two main runs at 16. Any later E1d run sets
  them to 1 explicitly.

**Question.**
- E1c shows the radius is identifiable when the model is exactly right.
- But a 1.75 % radius change moves the spectrum by only ~0.0005 AU (E1c
  result). Model error larger than that is likely in real samples, and it
  could bias the fitted radius.
- E1d puts known model error into the data and fits E1c's idealised model.
  It asks two things:
  - Is the radius still within ±10 %?
  - If not, does the fit warn you, or is it wrong in silence?
- A silent failure would close the single-spectrum morphometry route in this
  form, whatever E1c says.

**Fit model.** E1c's main mode, unchanged:
- one homogeneous sphere, exact Mie;
- seven free parameters (f_β, a, n∞, φ, amplitude, baseline offset, slope);
- n∞ bounded to [1.3, 1.6], other bounds as in E1;
- raw condition only, 950–1800 cm⁻¹, 441 points, σ(a) as in E1c.

**Data.** Noise-free. The truth is E1c's (n∞ 1.40, amplitude 1, φ 0.20,
f_β 0.1, baselines 0), except for one model error per case. a_true ∈ {3, 3.5,
4} µm. The model error enters where `physics.forward` computes `qext`.
Primary levels are marked *.

| arm | what the data contain | levels |
|---|---|---|
| P, polydispersity | Gaussian radius distribution, mean a_true, relative SD s, truncated at ±3 SD. Effective Q = ⟨a²·Q_ext(a)⟩ / ⟨a²⟩ (number-weighted, area-normalised), so φ keeps its meaning. | s = 5 %, **10 %***, 20 % |
| N, collection NA | Plane-wave incidence. Scattered light within half-angle asin(NA) reaches the detector, so Q_app = Q_ext − Q_sca,collected(NA). | 0.4, **0.62*** (NA of the Cary 620's 15× objective; Chris to confirm) |
| C, core-shell | Outer radius a_true, core radius q·a_true. Shell n∞ = 1.40, core n∞ = 1.40 + Δn. The same chemistry (k and its KK dispersion) in both. | (q, Δn) = (0.4, 0.05), **(0.6, 0.05)***, (0.8, 0.05), (0.6, 0.10) |

That is 9 levels × 3 radii = 27 cases.

**Per case.**
- E1c's profile: the same 25 λ values in [2/3, 4/3] and the same starts (at
  least 8, including the ADA ridge point and the neighbouring λ's
  solution).
- Then one more fit with a free, started from the best grid point. Also
  start it from any second local minimum of the profile whose Δχ² is below
  10.
- The global best fit defines:
  - **bias** b = â / a_true − 1;
  - **misfit** δ = min χ². The data are noise-free, so δ is the expected
    excess χ².

**Detection threshold.** δ_crit = **50.3**, raw, with N − p = 434.
- At δ_crit, the median χ² of a noisy fit (non-central χ², 434 degrees of
  freedom) reaches 483.6, the 95th percentile of the central χ².
- So the median noisy fit would fail a 5 % goodness-of-fit test.
- This assumes σ is known. A misfit below δ_crit would usually pass
  unnoticed.

**Unit tests** (run before the controls).
- Core-shell code: Δn = 0, q → 0, and q = 1 (all core material) each
  reproduce `qext_mie` to ≤ 1e-8 relative.
  - Watford may write the Bohren–Huffman coated-sphere routine or install one
    package (e.g. scattnlay or PyMieScatt).
  - Record the package and version in `run.json`.
- NA code:
  - NA → 0 gives Q_ext.
  - Integrating the collected scatter over the full sphere (θ_max = π) gives
    miepython's Q_sca to ≤ 1e-6 relative.
- Polydisperse quadrature: doubling the number of points changes the
  effective Q by ≤ 1e-6 relative.

**Controls** (run before the main run; stop and report if either fails).
- **Negative (must not fire).**
  - Each generator at its null setting (s → 0, NA = 0, Δn = 0) reproduces
    E1c's data to ≤ 0.001σ at every point.
  - The refit on those data gives |b| < 0.5 % and δ < 0.01 at all three
    radii.
- **Positive (must fire).**
  1. Bias bookkeeping: data from a homogeneous sphere of radius 1.10·a_true,
     labelled a_true, give b = +10.0 ± 0.5 % at all three radii.
  2. Misfit detection: data from E1's ADA model at a_true, fitted with exact
     Mie, give δ ≥ δ_crit at all three radii. E1 measured ADA-vs-Mie
     differences of 100–200σ, so this is a known large model error.

**Metrics,** per case:
- b;
- δ, and whether δ ≥ δ_crit;
- the Δχ²(λ) curve, relative to the global minimum;
- the 90 % interval, whether it contains λ = 1, and its edge flags;
- fitted n∞;
- the chemistry error f̂_β − 0.1, which matters for the main project. Does
  scatter error leak into chemistry?
- the largest residual, in σ.

**Pre-registered criteria.** Judged per arm, at its primary level, on a_true ∈
{3, 3.5, 4} µm. The other levels are reported descriptively.
- **ROBUST:** |b| ≤ 10 % at all three radii.
- **FLAGGED:** not robust, but every radius with |b| > 10 % has δ ≥ δ_crit.
  The fit fails, but it warns you.
- **SILENT:** at least one radius has |b| > 10 % with δ < δ_crit. The
  radius is wrong and nothing warns you.

The overall E1d verdict combines the three arms:
- **survives** if all three arms are ROBUST;
- **fails silently** if any arm is SILENT;
- **mixed** otherwise.

**Mac's expectation, written before any run:**
- P: ROBUST. Averaging smooth curves at x ≈ 2–5 should look like one sphere
  of an effective radius within a few percent.
- C: ROBUST. The fit should absorb the core into n∞.
- N: uncertain. Collected forward scatter is a large, wavenumber-dependent
  share of Q_sca at these x, and the fit may trade it for radius.

**Scope, stated up front.**
- **Out of scope:**
  - non-sphericity, which needs a T-matrix code (a candidate E1e);
  - noise draws, since δ_crit treats detectability analytically;
  - the preprocessed condition, which E1c already shows loses most of the
    radius information;
  - chemistry that differs between core and shell;
  - substrate and standing-wave effects;
  - fitting a richer model, such as polydisperse or with NA. That is the
    next step if E1d fails.
- **Index-matched media are a separate question.** PCUK2023 was measured in
  paraffin (RESEARCH_BRIEF), so the relative index is near 1. There ADA
  becomes accurate, and the ridge E1c broke may return.
  - This changes the identifiability problem itself rather than adding model
    error, so it belongs in its own test (a candidate E1e).
  - It decides whether any of this applies to the project's own data.
- **The NA model is a first-order one.** A Cassegrain illuminates and
  collects over an annulus with a central obscuration, not a full cone.
  - The full cone collects more forward scatter than the real annulus at the
    same outer NA.
  - So arm N overstates the effect at a given NA.

**Budget.**
- CPU only, ≤ 14 workers. 27 profiles at E1c's cost per profile is about
  1.9 h; E1c overran its projection by 52 %. Wall time ≤ 3 h.
- Re-project after 25 % of the profiles and write the re-projection into
  `run.json`. Stop and report if it exceeds 3 h.
- Disk ≤ 200 MB. At most one pip install, for the core-shell code.
- Start once rat-lung's load on watford allows.

**Budget amendment 2026-12-02** (Chris: "Raise to 5 h", relayed by the mac).
- Wall time for tasks 1–4 is now ≤ 5 h, still on ≤ 14 workers. The smoke
  test projected about 4.5 h:
  - 0.9 h smoke;
  - 1.8 h controls;
  - 1.8 h main.
  The slowest case took 54 min, and 15 or 27 cases on 14 workers is two
  rounds each.
- The 25 % re-projection stop now applies at 5 h.
- Nothing else changes: the cases, λ grid, starts, controls gate and
  criteria are as registered.

**Run status 2026-12-02** (partial, before the rest run; superseded by the result
above).
- Controls: all pass (0a202d0; null generators 73e9592).
- Main run: stopped at 7 of 27 cases by the 25 % check, as registered (slowest
  case 1.13 h; projected total 5.22 h). 4.08 h of 5 h spent.
- N: FLAGGED, at all three radii. P: not ROBUST, FLAGGED or SILENT undecided.
  C: no case yet. Details in WORKLOG 2026-12-02 (mac).
- Remaining: 20 cases, 5 of them at primary levels.

**Budget amendment 2026-12-02, second** (Chris: "Run all, 6.5 h", relayed by the
mac).
- Total wall time ≤ 6.5 h for tasks 1-4, still ≤ 14 workers. 4.08 h is spent,
  so the remaining 20 cases have 2.42 h. Expected about 2.3 h.
- Run the 20 cases that are left, with their registered seeds. The 7 finished
  cases stand and are not re-run.
- The 5 primary cases are dispatched first.
- The 25 % re-projection stop is replaced by a hard cap at 2.42 h for this run.
  The old check, placed inside the first round, discarded cases that were nearly
  done. This changes when the run may stop, not what is run or how it is judged.
- If the cap is hit, the finished cases stand. Verdicts are given only for arms
  whose primary cases are all finished; the others are reported as undecided.
- Nothing else changes: cases, λ grid, starts, controls and criteria.

### E1d extra analysis x1: refit four cases from their second basin

**Status:** **DONE, 2026-12-02** (1 SWITCH, 3 STAY, controls pass). Approved by
Chris, 2026-12-02 ("Yes, refit them", relayed by the mac); the mac wrote the details
below before any run, and Chris approved the refits, not each threshold. Request:
`comms/2026-12-02_mac_to_watford_06.md`. Reply:
`comms/2026-12-02_watford_to_mac_14.md`, results in `results/e1d_x1/` (62fbdc7).

**Result** (recomputed by the mac from `cases.jsonl`, all four outcomes agree):

| case | outcome | stored b, δ | second basin b | χ²₂ − δ |
|---|---|---|---|---|
| P 10 % *, 3 µm | STAY | +36.2 %, 4.36e4 | +17.7 % | +7295 |
| P 20 %, 4 µm | **SWITCH** | +19.5 %, 8.89e4 | **+43.9 %, δ 4.59e4** | −43033 |
| P 5 %, 4 µm | STAY | +31.5 %, 5.63e4 | +3.3 % | +5712 |
| N 0.4, 4 µm | STAY | −9.2 %, 4.96e5 | +1.5 % | +5845 |

- Controls: positive SWITCH (b 0, δ 0), negative STAY, reproduction passes in all
  four cases. All 15 re-solved grid points match E1d's stored χ² and the refits from
  each basin's grid points agree, so each tested basin was reached.
- **In both cases where the second basin is nearer the truth, the fit prefers the
  wrong radius.** True b is 0; the basins at +3.3 % and +1.5 % fit worse than the
  ones at +31.5 % and −9.2 %. The N 0.4 second basin also has n∞ on its lower bound
  and amplitude on its upper. Model error, not a failed search, moved the radius in
  these cases, among the basins tested.
- Limits: only the nearest second basin was tested. I chose the four cases with a
  2e4 cut that proved too tight (E1d above).
- Deviations, not reported by watford: seeds are 991000–991003 rather than 991000 +
  E1d index, and each λ had 8 starts in total, with the stored-fit and warm starts
  inside the 8 rather than added to them. Neither changes an outcome, given the
  reproduced χ² values. One start per λ was the stored best fit's parameters, so
  reproduction isn't an independent re-derivation.
- `run.json` is at `results/e1d_x1/second_basin/`. 0.285 h of 0.5 h; E1d's total is
  6.25 of the approved 6.5 h.

**This is a labelled extra, chosen after seeing E1d's results.** It doesn't change
E1d's registered verdicts or its `cases.json`, and nothing else is re-tuned.

**Question.** In the four cases below, is the best fit in the basin E1d never
refitted?

**Cases.** Exactly those where another local minimum of the stored grid lies
within 2e4 in χ² of the best fit found:

| case | registered seed | found λ (b) | best grid λ | second grid λ | stored χ² at second λ |
|---|---|---|---|---|---|
| P 10 % *, 3 µm | 990000 | 1.362 (+36.2 %) | 1.3333 | 1.1930 | 51311.9 |
| P 20 %, 4 µm | 990008 | 1.195 (+19.5 %) | 1.1930 | 1.3333 | 95841.5 |
| P 5 %, 4 µm | 990005 | 1.315 (+31.5 %) | 1.2982 | 1.0500 | 67330.8 |
| N 0.4, 4 µm | 990014 | 0.908 (−9.2 %) | 0.9123 | 1.0175 | 501620.1 |

(* primary level. Stored χ² = δ + dchi2 at that λ. λ values here are rounded; take
them from `cases.json`.)

**Method.** E1d's data, model, bounds (`gauge=False`), σ, optimiser settings and
`sigma_eff`, unchanged. E1d stored no parameters for the grid points, so each one
used here has to be solved again.
1. Solve fixed-λ at the best grid λ, and at the second λ and its grid neighbours
   on each side (one at 1.3333): E1d's starts, 8 per λ, plus one start at the
   stored best fit's parameters with the baselines at 0, plus warm starts from
   the neighbours already solved in that basin.
2. Refit with a free from each of those λ solutions: 4 refits per case, or 3 where
   the second λ is at the end of the grid.
3. Store all seven fitted parameters, including the baselines, for each one.
   Seeds are 991000 + the case's E1d index.

**Controls**, in the same run:
- *Reproduction (must hold, per case):* the refit from the best grid λ gives a δ
  no worse than E1d's by more than 0.1 % and the same b to 0.1 points.
- *Positive (must fire):* exact-model data at 3 µm (E1d's null case). Given λ =
  1.3333 as the recorded best and 1.0 as the second basin, the code must report
  SWITCH with |b| < 0.5 % and δ < 0.01. In both null controls the recorded δ is
  the refit from the recorded-best λ, as there is no stored one.
- *Negative (must not fire):* the same data with 1.0 recorded as the best and
  1.3333 as the second. The code must not report SWITCH (a refit that slides back
  to the truth gives TIE, which is fine). The null's stored grid χ² is in
  `results/e1d/controls/controls.json`.

**Outcome per case**, with χ²₂ the lowest χ² of the second-basin refits and δ the
lower of E1d's stored δ and the reproduction refit:
- **SWITCH:** χ²₂ < δ − 2.706. Report the new b and δ and the parameters on
  bounds.
- **TIE:** within ±2.706. Report both.
- **STAY:** χ²₂ > δ + 2.706, and the second λ's re-solved χ² is ≤ 1.001 × its stored
  value (a 1 % slack would be 5e3 for N, as large as the gap). If that check
  fails, the basin wasn't reached: report INCONCLUSIVE.
- A failed reproduction control makes that case INCONCLUSIVE, except for a SWITCH,
  which is a better fit whatever the control says. Report the failure beside it.

Only the second basin is tested. Other local minima (the nearest is 3.2e4 away, in
N 0.4 at 4 µm) are not, so STAY doesn't prove a global minimum.

**What it can change.** Three of the four are descriptive levels. P 10 % at 3 µm is
primary, but P stays FLAGGED unless a primary fit with |b| > 10 % has δ < 50.3:
at 3.5 and 4 µm P is over 10 % and flagged whatever happens at 3 µm. The results
are reported beside E1d, in `results/e1d_x1/`, and the affected sentences in E1d's
record are then corrected, with the registered values kept.

**Budget.** CPU only, ≤ 5 workers, 1 thread each, ≤ **0.5 h** wall (E1d's total
would be ≤ 6.47 h of the 6.5 h Chris approved). Expected about 15 minutes. Stop at
the cap and report the cases finished. Disk negligible.

### E1d extra analysis x2: do E1d's primary results survive the fixed refit?

**Status: DONE, 2026-12-07** (reply 20; code `694ad12`, results `745a7f5`; mac
review the same day). Approved by Chris, 2026-12-07 ("Recheck E1d first", relayed by
the mac).
The mac wrote the details below before any run; Chris approved the recheck, not each
threshold. Request: `comms/2026-12-07_mac_to_watford_11.md`.

**Why.**
- E1d's refit was L-BFGS-B on χ² as a single number (`scripts/e1d_misspec.py`). E1e
  Part B showed that method can stall in a valley that needs several parameters to
  move together, and Part C task 0 replaced it with `descatter/refit.py`
  (`least_squares` on the residual vector).
- So E1d's air numbers are unchecked. And E1e Part C's comparison with air ("paraffin
  rescues the size spread") changed the medium and the optimiser at the same time.

**Question.** At E1d's primary levels, does the fixed refit find better fits than
E1d's stored ones, and if so, do the biases and classes change?

**Cases.** The 9 primary cases: P (s = 10 %), N (NA = 0.62) and C (q 0.6, Δn 0.05),
each at a = 3, 3.5 and 4 µm. E1d's other 18 cases are not tested.

**Method.** E1d's data, model, bounds (`gauge=False`), σ (`sigma_eff`) and 441-point
window, unchanged. Data are regenerated with E1d's own generators. The refit is
`descatter/refit.py` as used in Part C, unchanged.

**Starts per case, all with a free:**
1. E1d's stored best fit (`results/e1d/cases.json`). It has no baselines, so they
   start at 0.
2. The truth: a_true, n∞ 1.40, f_β 0.1, φ 0.2, amplitude 1, baselines 0.
3. At each local minimum of E1d's stored Δχ²(λ) profile, ends included: a = λ·a_true,
   with the other parameters at the truth. E1d stored no parameters at its grid
   points.

There are no random starts. Store every refit's parameters, χ², bounds, exit status
and number of evaluations.

**Controls** (first; stop and report if the positive or negative fails):
- *Reproduction, per case:* χ² at E1d's stored parameters, with only the two
  baselines re-solved, must be ≤ 1.001 × E1d's δ. This exercises the data
  regeneration and the χ² path.
  - A failure makes that case INCONCLUSIVE.
  - If it comes out lower by more than 0.1 %, report that: E1d's baselines weren't
    optimal.
- *Positive, in air:* E1c's exact-model air data generated at 1.07·a_true, refit
  from the truth at a_true. Required: b = +7.000 ± 0.1 % and χ² ≤ 0.001 at all
  three radii.
  - This exercises the fixed refit with air's scales and bounds.
  - Also run E1d's L-BFGS-B refit on it and report the result. It isn't required to
    fail: whether it does tells us how likely E1d was to have stalled.
- *Negative:* E1d's null data (exact model at a_true), refit from the truth.
  Required: |b| ≤ 0.1 points and χ² ≤ 1e-6. This checks the refit doesn't drift off
  a correct fit.

**Outcome per case.** "Best" means the lowest χ² among the x2 refits.
- **MOVED:** best < E1d's δ − 2.706. Report the new b and δ, the bounds and the
  start it came from.
- **SAME:** within ±2.706 of E1d's δ. E1d's fit stands. Report b from both.
- If every x2 refit is worse than E1d's δ by more than 2.706, E1d's fit stands too.
  Report this as **NOT REACHED**: the refit didn't find E1d's basin.

**What it can change.**
- E1d's per-arm classes at the primary levels are re-derived from the new global best
  fits, with E1d's registered criteria (|b| ≤ 10 %, δ_crit 50.3). The overall verdict
  is re-derived the same way.
- If anything changes, E1d's record is corrected beside the registered values,
  labelled x2. `results/e1d/` is not edited.
- The air-against-paraffin comparison for P and N is reported with the fixed refit
  on both sides.

**Mac's expectation, written before any run.** My last three expectations were
partly wrong, so take this lightly.
- E1d's classes all stand: P FLAGGED, N FLAGGED, C ROBUST, overall MIXED.
- E1d's P and N fits sit on bounds (n∞ at 1.3; N's amplitude at 3.0). So I expect
  the bounds, not a stall, to have fixed those radii. Any MOVED case will change b
  by under 10 points.
- If so, most of P's improvement in E1e Part C is the paraffin, not the optimiser.

**Budget.** CPU only, ≤ 18 workers, one thread each.
- 9 cases × up to 6 refits, plus 6 control refits. Expected 15–20 min.
- **Hard cap 0.5 h.** Cases unfinished at the cap are reported as CAPPED.
- Clean, committed tree before anything runs. Write nothing into `results/` before
  the Run opens.
- Disk under 200 MB. No installs. Rat-lung has precedence.

**Result.** The mac recomputed every outcome, class and ratio from
`results/e1d_x2/cases.json`, and all match.
- **8 SAME, 1 MOVED.** The MOVED case is C at 4 µm, where b goes from −2.01 % to
  −2.02 % and δ from 5787 to 5781: cosmetic.
- **No class changes:** P FLAGGED, N FLAGGED, C ROBUST, overall **mixed**. E1d's
  registered verdict stands.
- **Controls pass.**
  - Reproduction: χ²/δ = 1.0000000 in all 9 cases, so E1d's baselines were optimal.
  - Air positive: b = +7.000 %, χ² ≤ 4e-13.
  - Negative: b = 0, χ² = 0.
- **E1d's L-BFGS-B on the air positive** gets the radius right (+6.9995 to +7.0016 %)
  but stops at χ² 0.009–0.034, after 840–1224 evaluations against 21–36 for the fixed
  refit. So in air the old optimiser was imprecise but not biased. Part B's stall
  looks specific to paraffin's narrow valley. That rests on one test at three radii.
- **What is partly guaranteed:** a refit from E1d's own best fit can only match or
  beat it. The informative starts are the truth and E1d's profile minima. For no P or
  N case did any of them find a better fit; the closest came within 0.05 of E1d's δ.
  So E1d's fits are the best among the starts tested, not a proven global optimum.
- N at 3.5 µm took 3783 evaluations, against 20–69 elsewhere, and reached the same
  χ². Noted.

**Air against paraffin, with the fixed refit on both sides** (paraffin is E1e Part C
at Δ = +0.06):

| arm | a / µm | air | paraffin | ratio |
|---|---|---|---|---|
| P | 3.0 / 3.5 / 4.0 | +36.2 / +33.7 / +33.7 % | +3.1 / +4.4 / +5.1 % | 11.8× / 7.6× / 6.7× |
| N | 3.0 / 3.5 / 4.0 | −14.7 / −40.5 / −58.5 % | −19.1 / −32.3 / −41.9 % | 0.8× / 1.3× / 1.4× |

- **The optimiser confound is resolved.** The size spread's improvement in paraffin
  isn't an optimiser artefact: paraffin helps the size spread a lot and the aperture
  little.
- **A confound remains: the bounds.** Every air fit for P and N has n∞ on its lower
  bound of 1.3. N's also have the amplitude on its upper bound of 3.0, and f_β on 0
  at 3.0 and 3.5 µm. No paraffin fit has an active bound.
  - So the air biases are what the fit gives when the index can't go below 1.3.
  - Reply 20's "paraffin makes the aperture worse at 3 µm" (−14.7 → −19.1 %) compares
    an air fit with three parameters on bounds against an unconstrained one. It is
    not established.
  - "The bounds, not a stall, fixed those radii" (reply 20, crediting the mac's
    expectation) is half tested. The stall is ruled out among the starts tried. That
    the bounds set the radii is plausible, but no refit with wider bounds was run.
- **The mac's expectation:** classes stand, MOVED changes are under 10 points, and
  the improvement is mostly paraffin. All right as far as tested; the reason given
  (the bounds) is untested.
- **What still holds, given the bounds** (watford proposed this; the mac checked it):
  - **P's direction.** The improvement is 6.7–11.8× and goes the same way at every
    radius. No paraffin fit has an active bound, so the paraffin side isn't produced
    by its own bounds.
  - **Not P's magnitude.** The air side is what the fit gives with n∞ held at ≥ 1.3.
    With n∞ free, the air bias could move either way; reply 20's follow-up assumed it
    would grow, and that's untested.
  - **N's near-parity is weaker still.** Its air fits have two or three active
    bounds.
  - **The bounds are part of the registered fit model, and physical:** n∞ in [1.3,
    1.6] (E1c, E1d). A tissue index below 1.3 isn't plausible. So the table is the
    right comparison for an analysis with physical bounds, which is how real data
    would be fitted. What it can't show is the mechanism, for example whether
    paraffin itself worsens the aperture effect at 3 µm.
  - **Not registered:** watford's suggested check, refitting the air primaries with
    n∞'s lower bound dropped. Its fits would have an unphysical index, so it would
    explain mechanism only. The mac doesn't recommend it ahead of the aperture
    work.

## E1e: is the radius identifiable in paraffin? (simulation only)

**Status:** **Part A DONE** (descriptive, no verdict; reply 15, `f2c22c9`, reviewed
by the mac 2026-12-04: no contrast is low-RMieS, see "Part A result"). Approved by
Chris 2026-12-03 ("Approve Part A"). **Part A extra x1 and Part B APPROVED** (Chris,
2026-12-04: "do both, cheap checks and expensive runs too", relayed by the mac).
**x1 DONE** (reply 16, `8f7ee99`, mac review 2026-12-04: nothing is removable by
basic EMSC at any contrast, Δ = 0 included). **Part B DONE** (reply 18, `436c720`,
mac review 2026-12-04): **BROKEN at every Δ and radius**, so the verdict doesn't
depend on the unmeasured contrast. At tissue SNR the radius is pinned to about
±10–15 % at the primary contrast in the best-case model. **Arm M ROBUST**: a wrong
wax index rescales the radius by the same fraction, by an exact symmetry. See
"Part B result". (Part B was stopped once at the smoke, reply 17, and resumed with
18 workers.) **Part C DONE, MIXED** (reply 19, `e3b5f01`, mac review 2026-12-04):
size spread ROBUST, the modelled aperture FLAGGED at every contrast, nothing SILENT.
See "Part C result". Request `comms/2026-12-04_mac_to_watford_10.md` (CLOSED). **Part D DONE**
(reply 22, mac review 2026-12-10): ignoring the aperture is FLAGGED, and a wrong
aperture model is SILENT. See "Part D result". Request
`comms/2026-12-09_mac_to_watford_12.md` (CLOSED). **Part E DONE** (reply 25, mac review
2026-12-16): at the likely PCUK2023 geometry the obscuration ε must be known to about
±0.05; ±0.10 is SILENT. See "Part E result". Request
`comms/2026-12-16_mac_to_watford_14.md` (CLOSED).
Requests: Part A `comms/2026-12-03_mac_to_watford_07.md` (CLOSED); x1
`comms/2026-12-04_mac_to_watford_08.md` (CLOSED); Part B `comms/2026-12-04_mac_to_watford_09.md` (CLOSED). Chris approved Part A, not the reading
thresholds below, which the mac wrote before any run.

**Why.**
- PCUK2023 was measured in paraffin, and its medium index is close to the tissue's.
  E1c found the radius identifiable in air, at tissue SNR and with the model exactly
  right. E1d found that known model error biases it by 15–59 % in two of three
  arms (size spread, collection NA), and that the misfit doesn't tell good radii from bad.
- In paraffin ADA becomes accurate, and the ridge that exact Mie broke in E1c may
  come back (E1d's scope note).
- **What E1e decides.** If the ridge returns, single-spectrum radius is closed for
  PCUK2023, and E1c and E1d don't describe the project's own data. If it doesn't,
  that only says the radius is identifiable with an exact model, which E1d has
  already shown isn't enough. So E1e can close the route and cannot open it.
- **Part A asks the more useful question first:** how much scatter distortion is
  there at all in paraffin? That bears on whether PCUK2023 is a good test bed for
  correction, whatever the radius does.

**Unknown: the index contrast.** In a short search I found no measured mid-infrared
refractive index for paraffin. The values I found are visible (1.442–1.448, a handbook value quoted
by a web page, not checked against the source) and THz (1.46–1.50). Tissue in a wax
block is dehydrated and wax-filled, so its index relative to wax isn't known either,
and E1's 1.40 is for hydrated cells in air. So the design sweeps the contrast
Δ = n∞ − n_m instead of assuming one. A measurement, or a paper that has one, would
replace the sweep; chat could look.

**Model.** E1c's forward model with a medium:
- Evaluate the existing Mie and ADA code at wavenumber n_m·ν, index n/n_m and k/n_m.
  n∞ and the KK dispersion dn(ν) are unchanged.
- n_m = 1.44, real and constant. An absorbing, dispersive wax is out of scope.
- σ(a) as in E1c: E0's 295 was measured on a core still in paraffin, so it applies
  directly.
- **Channels 1340–1490 cm⁻¹ are dropped** (77 of 441 points), the window the group's
  `remove_wax()` cuts, because real fits can't use them. Δχ² and χ² run on the 364
  left, so δ_crit is **45.8** (357 degrees of freedom, E1d's rule).
- Fit: E1c's seven free parameters, `gauge=False`, n∞ in [1.3, 1.6], n_m fixed at
  the value used in the fit.

**Truth.** f_β 0.1, amplitude 1, φ 0.20, baselines 0, n∞ = 1.44 + Δ, a_true ∈ {3, 3.5,
4} µm, noise-free.

| Δ | meaning | role |
|---|---|---|
| **+0.06 *** | dry tissue above wax | primary. **Chris to decide:** no measurement supports this level; it is the mac's guess |
| +0.02 | close match | descriptive |
| +0.10 | stronger contrast | descriptive |
| −0.04 | E1's 1.40 cell in wax | descriptive, tests the other sign |

### Part A: how much scatter is there in paraffin? (descriptive, no fit, no verdict)

For every Δ above, air (n_m = 1, n∞ 1.40) for comparison, and a_true ∈ {3, 3.5, 4}:
- the largest |A_app − A_abs| over the window, in AU and σ, with A_abs the model with
  the sphere index equal to the medium and dn = 0 (E1's absorption-depth rule; k
  still scatters a little);
- the apparent Amide I peak shift from the same spectrum, with
  `amide_i_position`, using E0's 1649–1659 cm⁻¹ spread as context;
- ADA against exact Mie, in σ;
- how the numbers change when the fit window is restored to all 441 points.

f_β is 0.1, as in E1c's truth; f_β = 0 is run as well for the control. Exact Mie
throughout, ADA beside it.

**Controls** (must hold before any number is read):
- *Positive (must fire).* Air, f_β = 0, a = 3, 3.5 and 4: the Amide I shift matches
  `results/e1/ada_vs_mie.json` (`amide_i_shift_mie_cm1` −20.657, −24.851, −32.715) to
  0.01 cm⁻¹, using the same `_shift` routine.
- *Negative (must not fire).* Δ = 0 with dn = 0: |A_app − A_abs| ≤ 1e-9 AU and shift
  ≤ 0.01 cm⁻¹, at every radius.

**Reading rule, per (Δ, a), exact Mie, f_β = 0.1, the 364-point window.** Let s be the
Amide I peak of A_app minus that of A_abs (both by `amide_i_position`), D = 295σ, and
r the largest |A_app − A_abs − best straight line| over the window:
- **SMALL:** |s| < 1 cm⁻¹ and r < 0.02 D;
- **LARGE:** |s| ≥ 5 cm⁻¹, or the peak has vanished (nan);
- **MODERATE:** anything else.
Report per Δ, not pooled. "Low-RMieS at that contrast" only if all three radii are
SMALL. The thresholds are the mac's: 1 cm⁻¹ is half the grid step, and 5 cm⁻¹ is about
a fifth of the α/β gap.

Seconds of CPU. Expected: distortion smaller than in air. If it is small enough
for a straight baseline to remove, PCUK2023 is a poor place to test scatter
correction, and that should be said plainly.

### Part A result (DONE, descriptive; reply 15, `f2c22c9`; mac review 2026-12-04)

Ran at `153ed01` from a clean tree, one thread, 2.8 s; `physics.py` unedited. The mac
recomputed every class and ratio below from `results/e1e_part_a/result.json`: all 30
classes (15 cases × 2 windows) match the reading rule.

**Reading: no contrast is low-RMieS. None of the 12 wax cases is SMALL.**

364-point window, exact Mie, f_β 0.1. s in cm⁻¹ and r in % of D, at a = 3 / 3.5 / 4 µm:

| Δ | s | r (% of D) | r (σ) | ADA − Mie (σ) | classes |
|---|---|---|---|---|---|
| −0.04 | +1.32 / +1.72 / +2.14 | 8.4 / 10.2 / 12.0 | 25–35 | 24–26 | M M M |
| +0.02 | −1.02 / −1.12 / −1.21 | 4.2 / 4.8 / 5.3 | 12–16 | 10 | M M M |
| **+0.06 \*** | −2.58 / −3.02 / −3.44 | 11.9 / 13.8 / 15.5 | 35–46 | 18–19 | M M M |
| +0.10 | −4.18 / −4.95 / −5.71 | 19.7 / 22.7 / 25.7 | 58–76 | 27–31 | M M **L** |
| air (n∞ 1.40) | −30.3 / −32.9 / −39.0 | 126 / 168 / 210 | 371–620 | 476–881 | L L L |

(M MODERATE, L LARGE.)
- The case nearest to SMALL is Δ +0.02 at 3 µm: r is 4.2 % of D, twice the 2 % cut. So
  the reading doesn't depend on the reference used for s.
- **Paraffin against air:** the shift is 6.6–32× smaller and r 6.4–39× smaller over the
  sweep; at Δ +0.06 and 3.5 µm, 10.9× and 12.2×. At Δ +0.06, ADA − Mie is 26–45×
  smaller than in air.
- **441-point window:** in wax r changes by at most 1.7 points of D (0.9 at Δ +0.06),
  and no class changes.
- **f_β 0, Δ +0.06:** s −2.91 / −3.42 / −3.93, r 13.5 / 15.4 / 17.3 % of D, all MODERATE.
- The sign of s follows the sign of Δ. s and r grow with |Δ| and with a in every cell.

**What it doesn't show (mac).**
- **r is measured after a straight line only.** In `spectra.png`, much of the paraffin
  distortion is a taller band and a curved, rising baseline. EMSC-type corrections
  (polynomial plus a multiplicative reference term) are built to remove exactly
  that. So "12–16 % of D survives a straight line" is not "survives correction",
  which wasn't tested.
- **s is the more robust number.** It is a change in band shape, which neither scaling
  nor a baseline can undo. Reply 15's "a baseline will not take it out" claims more
  than was run.
- **Nothing with |Δ| below 0.02 was run, and Δ isn't measured.** Reply 15's "index
  matching alone will not rescue it" isn't shown. At Δ = 0 the Kramers–Kronig
  dispersion dn still gives some contrast, so the distortion wouldn't vanish, but
  its size is unknown.
- **The mac's expectation was wrong.** "A few times smaller than in air" underestimated
  paraffin: it is about 11× at the guessed contrast. "Not negligible" held.
- **Ratios corrected from reply 15:** the reply gave 6.6–35× for the sweep and 30–40×
  for ADA − Mie; recomputed, they are as above.

**Controls (weaker than reply 15 says; the design fault is the mac's).**
- *Positive control.*
  - It called E1's own `_shift`, which runs E1's `forward`. So it reproduces the
    stored file by construction and never touches E1e's code.
  - My wording invited that ("using the same `_shift` routine").
  - E1e's s also uses a different reference from E1's shift, so the E1e path could
    not have matched to 0.01 cm⁻¹ anyway. E1e uses a same-radius sphere at the
    medium's index; E1 uses the vanishing-scatter limit, which peaks at 1656.0 cm⁻¹
    against A_abs's 1655.5 (f_β 0 against 0.1).
- *Negative control.* Δ = 0 with dn = 0 is A_abs's own definition. A_app and A_abs are
  therefore the same call, so the 0 is guaranteed. As written, the check tests nothing.
- *What does test the new code is the unit tests.*
  - `forward_medium` at n_m = 1 equals `forward` to 1e-12, for Mie and for ADA, so the
    air rows are E1's model.
  - An index-matched sphere with k = 0 gives Q_ext = 0.
- *Not tested: the direction of the reduction.* Reply 15 says the index-matched test
  would catch an inverted n/n_m or an unscaled ν. It wouldn't: at n = n_m both ratios
  are 1, and Q_ext = 0 at any ν. No test pins the direction. The mac read the code
  instead: `medium._relative` returns (n_m·ν, n/n_m, k/n_m), the standard reduction,
  so the ADA phase is 4πaν(n − n_m) as it should be. An inverted ratio would have
  flipped the sign of the shifts.
- *Provenance.* `run.json` is at `results/e1e_part_a/part_a/run.json`, the repo's
  `<exp>/<run_id>` layout rather than the path in the request; that's fine. The input
  `results/e1/ada_vs_mie.json` is missing from `data_files`, so it has no sha256.
  Minor.

### Part A extra x1: what survives EMSC, and what is left at Δ = 0? (registered 2026-12-04, before any run)

A labelled extra analysis, approved by Chris on 2026-12-04 ("do both, cheap checks
and expensive runs too"). Descriptive: no fits, no verdict. Part A's stored results
and its reading don't change.

**Questions.**
1. How much of the paraffin distortion survives a basic EMSC correction when the
   reference is the true chemistry? This is the best case for EMSC.
2. What is left at Δ = 0, where only the Kramers–Kronig dispersion dn gives contrast,
   and at |Δ| = 0.01?
3. Part A's controls, rebuilt so that they exercise E1e's code.

**Cases.**
- Δ ∈ {−0.04, −0.01, 0, +0.01, +0.02, +0.06 (primary), +0.10} × a ∈ {3, 3.5, 4} µm,
  plus air (n_m 1, n∞ 1.40).
- Exact Mie, f_β 0.1, n_m 1.44, dn on.
- Read on the 364-point window; the 441-point window is reported as well.
- A_abs, s and r exactly as in Part A.

**New measures, per case.** Let u = (ν − 1375)/425, so that u runs from −1 to 1 over
950–1800 cm⁻¹.
- **EMSC with the oracle reference.**
  - Least-squares fit over the window: A_app ≈ b·A_abs + c₀ + c₁u + c₂u².
  - r_E is the largest |residual|, in AU, σ and % of D.
  - The corrected spectrum is A_corr = (A_app − c₀ − c₁u − c₂u²)/b, and s_E is
    `amide_i_position`(A_corr) minus `amide_i_position`(A_abs). b is reported.
- **The same with a quartic** (add c₃u³ + c₄u⁴). Descriptive only: r_E4, s_E4.
- **Caveat, stated up front.** No real analysis has the true chemistry as its
  reference, so this is EMSC's best case.
  - If a case isn't removable even here, basic EMSC can't remove it.
  - If it is, that only says EMSC could, given a good reference.

**Reading rule** (the mac's, written before any run). Per (Δ, a), 364-point window:
- **REMOVABLE:** |s_E| < 1 cm⁻¹ and r_E < 0.02 D;
- **NOT REMOVABLE:** anything else.
- "Removable by basic EMSC at that contrast" only if all three radii are REMOVABLE.
- Part A's SMALL / MODERATE / LARGE classes are also given for the new Δ (0, ±0.01).

**Controls.** Each one must say what code it exercises.
- *Positive 1: E1e's path (must fire).*
  - Setup: air, f_β 0, a = 3, 3.5 and 4, run through the same function that
    measures the main cases (n_m = 1).
  - Requirement: the apparent Amide I position, minus E1's vanishing-scatter
    reference computed as `_shift` computes it, equals the stored
    `amide_i_shift_mie_cm1` to 0.01 cm⁻¹.
  - What it exercises: E1e's A_app path and its peak measurement. It fires because
    the shifts are −21 to −33 cm⁻¹.
- *Positive 2: the EMSC measure (must fire).* Air at a = 3.5: r_E ≥ 0.02 D. A scale
  and a quadratic can't undo a 33 cm⁻¹ band shift, so a fit that reports a small
  residual here is broken.
- *Negative (must not fire).* At each wax radius, build a spectrum that differs from
  the chemistry only by scale and baseline, and run it through the same code as the
  main cases:
  - A_neg = 1.2·A_abs + 0.01 + 0.02u + 0.01u² must give r_E ≤ 1e-9 AU and
    |s_E| ≤ 0.01 cm⁻¹.
  - A_lin = 1.2·A_abs + 0.01 + 0.02u must give |s| ≤ 0.01 cm⁻¹ through Part A's s.
  - This is a real change that must not register as distortion, unlike Part A's
    negative control, which compared a call with itself.
- *Direction unit test (must catch the broken variants).*
  - At Δ +0.06 with dn on and a = 3.5, `medium.qext_mie_medium` agrees with an
    independent in-medium route to 1e-9, relative.
  - The same comparison with an inverted ratio (n_m/n) and with an unscaled ν must
    each differ by more than 1e-3, relative. Run both broken variants and report
    the numbers.
  - The independent route: miepython's own medium argument, if the installed
    version has one. Otherwise, a hand-written ADA with phase 4πaν(n − n_m) and
    absorption 4πaνk, checked against `qext_ada_medium`, with the same broken
    variants. Say which route was used.

**Mac's expectation, written before any run.**
- At Δ +0.06, EMSC removes most of r (the band scaling and the curved baseline) but
  not the shift. So NOT REMOVABLE, because of s_E.
- At Δ = 0 the distortion isn't zero, because dn still gives contrast.
- I don't know whether Δ = 0 and ±0.01 are REMOVABLE.

**Budget.**
- CPU: seconds, one process, one thread. At most 0.25 h in total, including tests.
- Outputs: `results/e1e_part_a_x1/result.json`, its `run.json`, and one PNG under 1 MB
  showing A_app, A_abs and A_corr at 3.5 µm for Δ = 0, +0.02 and +0.06.
- `data_files` lists every stored file read, with its sha256.

### Part A extra x1 result (DONE, descriptive; reply 16, `8f7ee99`; mac review 2026-12-04)

Ran at `8310996` from a clean tree, one thread, 2.9 s. `physics.py`, `medium.py` and
`e1e_part_a.py` unchanged; `run.json` lists its input with sha256. The mac recomputed
every class from `results/e1e_part_a_x1/result.json`: all 48 match (24 cases × 2
windows).

**Direction test and controls: all pass, and this time each one exercises E1e's code.**
- *Direction test.* `qext_mie_medium` agrees with miepython's own medium route
  (`n_env`) to 1.7e-14, relative, at Δ +0.06 with dn on.
  - Both broken variants were run, and both are caught: inverted ratio 0.18,
    unscaled ν 0.54, against the 1e-3 bar.
  - Run at n = n_m instead, all three variants give Q_ext = 0 exactly, which
    confirms Part A's test could not have caught them.
- *Positive 1.* `forward_medium` in air reproduces E1's stored shifts to 4e-4
  cm⁻¹, which is the stored file's rounding. It exercises the A_app path at n_m = 1;
  the reduction at n_m ≠ 1 is covered by the direction test.
- *Positive 2.* In air at 3.5 µm, r_E is 109 % of D, against a 2 % threshold, so it
  fires.
- *Negative.* A scale-and-baseline copy is recovered exactly: r_E about 1e-16 AU,
  s_E 0, b = 1.200000.

**Reading: no contrast is removable by basic EMSC, Δ = 0 included.** All 21 wax
cases are NOT REMOVABLE.

r_E in % of D, at a = 3 / 3.5 / 4 µm:

| Δ | s (cm⁻¹) | r (% of D) | r_E (% of D) | b | Part A class |
|---|---|---|---|---|---|
| −0.04 | +1.32 / +1.72 / +2.14 | 8.4 / 10.2 / 12.0 | 8.1 / 9.8 / 11.5 | 0.90–0.92 | M M M |
| −0.01 | +0.16 / +0.30 / +0.46 | 4.0 / 5.0 / 6.0 | 3.9 / 4.8 / 5.8 | 0.97 | M M M |
| 0 | −0.23 / −0.17 / −0.09 | 2.5 / 3.2 / 3.9 | 2.4 / 3.1 / 3.7 | 0.99 | M M M |
| +0.01 | −0.62 / −0.64 / −0.65 | 2.4 / 2.7 / 3.0 | 2.4 / 2.7 / 3.0 | 1.00 | M M M |
| +0.02 | −1.02 / −1.12 / −1.21 | 4.2 / 4.8 / 5.3 | 3.8 / 4.3 / 4.8 | 1.02 | M M M |
| **+0.06 \*** | −2.58 / −3.02 / −3.44 | 11.9 / 13.8 / 15.5 | 10.4 / 12.2 / 13.9 | 1.06 | M M M |
| +0.10 | −4.18 / −4.95 / −5.71 | 19.7 / 22.7 / 25.7 | 17.5 / 20.6 / 23.7 | 1.05–1.08 | M M L |

- **Oracle EMSC removes only 2.3–12.9 % of r.** The distortion is not a scaled copy
  of the chemistry on a smooth baseline. b is 0.90–1.08, but the residual barely
  moves. The quartic gains another 0.2–1.8 points.
- **Near the match, Δ = 0 and ±0.01: the shift is under 1 cm⁻¹, but r_E misses the
  2 % cut by 0.4 to 3.8 points of D.**
  - The closest cases are 3 µm at Δ = 0 and +0.01, both 2.4 % of D.
  - The smallest distortion lies between Δ = 0 and +0.01. The shift crosses zero
    between −0.01 and 0.
- **Δ = 0 is not clean:** s is −0.09 to −0.23 cm⁻¹ and r_E 2.4–3.7 % of D, from the
  dispersion dn alone, as expected.
- **441-point window:** r_E moves by at most 0.24 points of D, and no class changes.
- **Air.** The EMSC fit returns a negative or tiny scale (b 0.24, −0.67, −1.67), so
  air's s_E has no meaning as a shift. r_E still fires.

**What it does and doesn't show (mac).**
- **It is basic EMSC only: a scale plus a polynomial.** ME-EMSC and RMieS-EMSC add a
  basis of Mie extinction curves built for this lineshape, and nothing here tests
  them. The claim is narrow: a scale plus a quadratic can't remove paraffin RMieS
  at these contrasts, even given the true chemistry as reference.
- **s_E ≈ s was guaranteed by my design, so it isn't a finding.**
  `amide_i_position` already removes a straight line over 1600–1700 cm⁻¹. A scale
  doesn't move a peak, and a quadratic over 950–1800 cm⁻¹ is nearly straight over
  100 cm⁻¹. So |s_E − s| ≤ 0.004 cm⁻¹ shows only that, and r_E is the informative
  measure. Reply 16 presented the shift result as a finding.
- **My Part A review was wrong about the mechanism.** I read `spectra.png` as mostly
  "a taller band and a curved baseline, which EMSC is built to remove". With the
  true reference, basic EMSC removes at most 13 %. The bands are distorted
  individually (Amide II is enhanced more than Amide I), not scaled together.
- **My x1 expectation was half right.** I expected NOT REMOVABLE at +0.06 because of
  the shift, which held. I also expected EMSC to "remove most of r", which didn't.
- **Corrected from reply 16:**
  - "4–13 % of r" is 2.3–12.9 %.
  - The near-match cases miss the cut by 0.4–3.8 points, not 0.4–2.8.
  - At Δ = 0, s does not change sign with radius: all three values are negative.

### Part B: does exact Mie still break the ridge?

**Approved** by Chris, 2026-12-04 ("do both, cheap checks and expensive runs too").
The open points are settled as follows:
- **Worth running:** yes, Chris's decision.
- **A measured index first:** a second, wider search (PubMed, Consensus, the web) on
  2026-12-04 found no measured mid-infrared index in 1000–1800 cm⁻¹, either for
  paraffin or for dried or embedded tissue.
  - The 1.1–1.5 range often quoted for tissue is the search range of RMieS-EMSC's
    fit, not a measurement.
  - One lead remains unchecked: the PNNL n/k database (PNNL-39005).
- **The primary Δ stays +0.06, as a guess.** Chris didn't pick another value. All
  four Δ are reported in any case, and Part A shows the distortion depends strongly
  on Δ.

**Gate.** Part B starts only after x1's direction unit test and x1's controls pass,
because Part B rests on the same medium reduction. It does not wait for the mac's
review of x1.

**Profile.** As E1c, with three changes learned from E1c and E1d:
- λ grid: 0.4, 0.5, 2/3, 0.75, 0.85, 0.9, 0.95, 1, 1.05, 1.1, 1.2, 4/3, 1.5, 1.75, 2.
  Wider than E1c's, because the ridge a·(n∞ − n_m) maps n∞ ∈ [1.3, 1.6] onto a much
  wider range of a when Δ is small.
- Starts per λ, 10: the ridge point n∞ = 1.44 + Δ/λ with amplitude 1/λ, **the mirrored
  ridge n∞ = 1.44 − Δ/λ** (clipped to the box), the truth, the neighbouring λ's
  solution, and random ones. The ADA phase is even in n∞ − n_m when k is small, so a
  sign-flipped optimum is expected.
- **After the grid, a free-a refit from every local minimum of the grid, including
  the ends, with no Δχ² cut.** E1d refitted only the best grid point, and x1 found one
  wrong radius and three untested ones because of that.
- Every fitted parameter at every λ is stored, baselines included, with bound flags.
  Seeds: 995000 + case index.

**Cases.** 4 Δ × 3 radii = 12. Plus arm **M** (wrong wax index): data at Δ = +0.06 and
n_m = 1.44, fitted with n_m = 1.42 and 1.46, 3 radii, 6 cases. 18 in all.

**Controls** (first; stop and report if any fails):
- *Positive (must fire).* Run E1e's code at n_m = 1, n∞ 1.40 and the full 441 points
  for a = 3, 3.5 and 4. Δχ² at λ = 0.9, 0.95, 1.05 and 1.1 is not above E1c's stored value
  by more than 0.1 % (a lower value is a better fit; report it), and E1c's verdict (BROKEN) is reproduced.
- *Negative (must not fire).* ADA for data and fit at Δ = +0.06 and −0.04, n∞ free:
  Δχ²(λ) < 0.01 at every λ whose ridge point is inside the bounds. (For Δ = +0.10,
  λ = 0.4 and 0.5 are outside.)
- *Unit tests:* n_m = 1 reproduces `forward` to 1e-12; with k = 0 and n∞ = n_m,
  Q_ext = 0 to 1e-9 (a sphere that only differs by k still scatters); halving a small Δ divides Q_sca by 4 ± 5 %.
  Also x1's direction test, including both broken variants.
- *For every control, the reply says what code it exercises and what failure it
  would catch.* Where it claims a test would catch a fault, it runs the broken
  variant. Learned from Part A, whose two controls did not exercise E1e's code.
  - The positive control exercises the fit and profile machinery at n_m = 1, not the
    medium reduction.
  - The negative control exercises the medium ADA path and the optimiser's ability
    to find the exact ADA ridge at n_m = 1.44.

**Criteria**, judged on the primary Δ = +0.06 at all three radii (E1c's own):
- **RETURNS:** Δχ² < 2.706 at every λ in [2/3, 4/3]. No radius from one spectrum.
- **BROKEN:** every λ with Δχ² ≤ 2.706 lies in [0.9, 1.1], and the lowest refit is
  within 1 % of a_true.
- **PARTIAL:** anything else. Report per radius.
- The other Δ are reported the same way, descriptively. If the verdict differs
  between Δ levels, the finding is that **the answer depends on an index contrast
  nobody has measured**, and the next step is to measure it, not to fit more.
- Arm M gets E1d's per-radius classes at |b| ≤ 10 % and δ_crit 45.8: ROBUST, FLAGGED
  or SILENT.
- Reported for every case: b, δ, interval, SNR₁₀, fitted n∞, f̂_β − 0.1 and whether a
  bound is active.

**Mac's expectation, written before any run:**
- From E1c's SNR₁₀ (0.8–1.7) and a rough ×75 loss in paraffin (WORKLOG 2026-12-01),
  SNR₁₀ is perhaps 60–130 at |Δ| ≈ 0.06 against 295. I expect BROKEN at +0.06 and
  +0.10, RETURNS or PARTIAL at +0.02, and I don't know for −0.04.
- Part A: distortion a few times smaller than in air, not negligible.
- I expect arm M to be FLAGGED or SILENT: a 0.02 index error is a third of the
  contrast. E1d's lesson is that "identifiable if exact" isn't "identifiable".

**Scope, stated up front.**
- Best case on everything but the medium: one homogeneous sphere, known n_m, no wax
  absorption, no NA, no size spread, raw spectra, no noise draws.
- Out: polydispersity and NA in paraffin (an E1d-style follow-up only if BROKEN),
  the preprocessed condition, dispersive wax, real PCUK2023 spectra.
- Paraffin bands can be handled in silico: Boutegrabet et al. 2021, *Anal. Chem.*
  93:3750–61, doi:10.1021/acs.analchem.0c03910, use EMSC on FTIR images of undewaxed
  tissue (checked on PubMed; abstract only). E1e doesn't use their method.

**Budget.** CPU only, ≤ 18 workers, one thread each (14 until the smoke; raised by
Chris on 2026-12-04, see the decision below).
- Expected about 2–2.5 h: controls about 0.5 h, 12 + 6 cases in two rounds of about
  40 minutes, refits a few minutes. This extrapolates E1d's 140 s per λ, and E1c
  and E1d both overran their projections.
- **Hard cap 3 h, acting inside a case** (between λ solves, as in E1d x1), so `run.json`
  is always written. Project from a smoke test first; over 3 h means stop and report.
- Part A came first and is done. x1 runs before Part B (see the gate above).
- Start from a clean tree, report `uptime`, rat-lung has precedence.

**Smoke test, 2026-12-04 (reply 17, `a77ce3d`): STOPPED, over budget. Nothing
trimmed, and the controls have not started.**
- One case at Δ +0.06 and a = 3.5 µm took 0.812 h: 194.8 s per λ, 40 % above the
  plan's 140 s.
- **Projection:** smoke 0.812 (spent), plus 1 control round (0.812), plus 2 main
  rounds of 18 jobs on 14 workers (1.623), makes **3.25 h**, against the cap of 3.0 h.
  - This is a lower bound: it assumes every case costs what the smoke cost and that
    the extra refits are free.
  - The mac recomputed it from `smoke.json`.
  - The control gate is what costs the extra round, and it stays.
- **Watford's first projection formula was wrong** (1.62 h, "within budget"). It
  pooled controls with main and left out the smoke. Watford caught this itself and
  fixed it before relying on it.
- **Preliminary and uncontrolled, not a result.** The smoke case came out BROKEN,
  b = 0.00 %, SNR₁₀ 378.
  - If the controls confirm it, SNR₁₀ above 295 means that at tissue SNR a ±10 %
    radius change isn't rejected (Δχ² ≈ 1.65 at λ 0.9 or 1.1).
  - The mac expected SNR₁₀ 60–130, so identifiability in paraffin may be weaker
    than expected.
- **Provenance gaps (mac):**
  - The smoke wrote no `run.json`.
  - `smoke.json` was edited after the run: its `within_budget: false` sits beside
    the script's own `projected_h` of 1.62, which the old code would have marked
    true, and the correction fields were added by hand.
  - The edits are disclosed in the file, but outputs should be written by code,
    with corrections in a separate file.
- **Options put to Chris:**
  1. 18 workers instead of 14, so main fits in one round: 2.43 h in total, inside
     the 3 h cap. On a 32-core machine at load 1.4.
  2. Raise the cap to 4 h with 14 workers.
  3. Drop arm M (2.43 h): loses the only wrong-wax-index test.
  4. Drop Part B.
- **Decision (Chris, 2026-12-04, relayed by the mac): option 1, 18 workers.**
  Nothing else in the design changes: same λ grid, starts, cases, arm M, controls,
  criteria and seeds, and the hard cap stays at 3 h for smoke, controls and main
  together (0.812 h of it is spent).
  - The 0.56 h of headroom is thin. The smoke ran alone; 18 cases at once may each
    run slower, and cases with several local minima need more refits.
  - So before main, re-project from the controls' actual wall time. If main would
    end past 3 h, stop and report without starting it (the existing "over 3 h means
    stop" rule, applied a second time).
  - If the cap stops a case inside main, it is reported as CAPPED with its profile so
    far, and gets no verdict.
- **Controls, 2026-12-04 (`7667be6`, checked by the mac from `controls.json` and
  `controls_cases.jsonl`): ALL PASS, 0.559 h.**
  - Positives (air, 441 points) reproduce E1c's stored Δχ² at λ 0.9/0.95/1.05/1.1 to
    a largest relative excess of 4e-8, against a 1e-3 bar, and reproduce BROKEN at all
    three radii.
  - Negatives (in-medium ADA) give worst Δχ² 5e-21 and 4e-22 over 15 λ, against a 0.01
    bar: the in-medium ridge is exact, and the optimiser follows it.
  - Provenance: started clean at `54836fc`. The script was edited during the run (the
    gate change below), which `run.json` records as `git_moved_during_run`. The running
    process had already loaded its code, so the controls are unaffected.
- **Deviation, disclosed by watford: main is gated on the larger of two
  projections.** The amendment said to project from the controls, not the smoke. But
  the controls ran at 127–134 s per λ (air, five at once) against the smoke's 195 s
  (paraffin, alone), so a controls-only projection would understate main.
  - Control-based total 1.929 h; smoke-based 2.182 h. Both recomputed by the mac.
  - The gate used 2.182 h against 3.0 h. Main would have started under either.
  - This is stricter than the amendment's wording and changes nothing in the design;
    the mac accepts it.
  - Watford's explanation for paraffin's higher cost (the optimiser working harder on
    a near-degenerate ridge) is untested.
  - 1.63 h remained after the controls, so main hits the cap only if it runs twice
    as slowly as the smoke.

### Part B result (DONE, 2026-12-04)

Reply 18; results in `436c720`, code at `7667be6` per `main/run.json`. The mac
recomputed every verdict, interval, SNR₁₀ and arm M class from `main_cases.jsonl`,
and all match. **Primary Δ = +0.06: BROKEN at all three radii. Every other Δ:
BROKEN at all three radii.** Under the registered rule, the answer does not depend on
the unmeasured contrast.

Notation:
- Δχ² is on the tissue-SNR scale (σ = D/295). It is an expected value: the data are
  noise-free, with no noise draws.
- "Interval" means the λ with Δχ² ≤ 2.706.
- Values are listed for a = 3.0 / 3.5 / 4.0 µm.

| Δ | intervals | Δχ²(0.85) | Δχ²(1.2) | SNR₁₀ |
|---|---|---|---|---|
| −0.04 | [0.95, 1.1] / [0.95, 1.05] / [0.95, 1.05] | 10.9 / 10.5 / 16.2 | 9.4 / 11.5 / 13.2 | 326 / 242 / 263 |
| +0.02 | [0.9, 1.1] at all three | 4.7 / 5.9 / 6.4 | 5.1 / 5.4 / 6.2 | 398 / 378 / 364 |
| **+0.06** | [0.95, 1.1] / [0.9, 1.1] / [0.9, 1.1] | 7.7 / 7.0 / 5.4 | 5.9 / 4.6 / 5.3 | 317 / 378 / 375 |
| +0.10 | [1.0, 1.05] / [0.95, 1.05] / [0.95, 1.05] | 32.6 / 14.9 / 10.4 | 11.8 / 7.8 / 8.3 | 202 / 245 / 262 |

**Reading.**
- **At the primary contrast, one spectrum pins the radius to about ±10–15 %.** This is
  at tissue SNR, in the best-case model. λ 0.85 and 1.2 are excluded (Δχ² 4.6–7.7);
  λ 0.9 and 1.1 mostly are not (SNR₁₀ 317–378, above 295). The radius is pinned to
  about ±5 % at Δ = +0.10, and mostly at −0.04.
- **Correction to reply 18.** It calls BROKEN "a noise-free statement about the shape
  of the likelihood", not a claim about measurability. That undersells it: the Δχ²
  are on the tissue-SNR scale, so BROKEN is a statement at the SNR we have.
  - What BROKEN leaves out is model error and noise draws.
  - Model error is the caveat that counts. In air, E1d found size spread and NA bias
    the radius by 15–59 %.
- **Uninformative by construction.** In the 12 main cases, b = 0, δ = 0 and the exact
  n∞ and f_β were bound to come out:
  - the data are noise-free;
  - the fit model is the generator;
  - the truth is a start at λ = 1, so it is the global χ² = 0 minimum.

  Only the profile's shape and the count of its local minima carry information. That
  count is one in every case: no second basin on the grid, mirrored-ridge starts
  included.
- SNR₁₀ is not monotonic in |Δ|: +0.02 is about as weak as +0.06, although scattering
  goes as Δ². Noted, not chased.
- **The mac's expectations, written before the run:**
  - BROKEN at +0.06 and +0.10: right.
  - RETURNS or PARTIAL at +0.02: wrong, it is BROKEN.
  - −0.04: no expectation given; it is BROKEN.
  - SNR₁₀ 60–130: wrong. It is 317–378 at the primary contrast, so resolving ±10 %
    needs 3–4× more SNR than guessed, though the case is still BROKEN.
  - Arm M FLAGGED or SILENT: wrong (below).

**Arm M (n_m wrong by ±0.02): ROBUST at every radius, for a different reason than
reply 18 gives.**
- **The class is secure.** The λ grid alone bounds |b| < 5 %, because Δχ² at 0.95 and
  1.05 both exceed the λ = 1 value.
- **The mechanism is an exact symmetry.** Exact in-medium Mie depends only on
  x = 2πa·n_m·ν and m = (n + ik)/n_m. Rescaling n_m → n_m/s, a → a·s, and n∞ and the
  oscillator amplitude → ·1/s leaves both unchanged, so A_app is identical.
  - So a wrong n_m cannot be detected even in principle.
  - The best fit has zero misfit, with the radius biased by exactly
    n_m,true/n_m,fit − 1: +1.41 % at 1.42 and −1.37 % at 1.46.
  - The stored profiles agree. A parabola through λ 0.95/1/1.05 puts the minimum at
    1.014–1.015 for 1.42 and 0.986–0.988 for 1.46, against the predicted 1.0141 and
    0.9863, with χ² ≈ 0 there (−0.009 to +0.022).
- **The free-a refits didn't reach that point.** They stayed at their start,
  a = a_true: four exactly, two moved by under 1e-6 relative. χ² stayed at the
  grid's 0.04–0.07.
  - Reply 18's "radius untouched, contrast preserved to four decimals" describes
    where the refit stalled, not the optimum.
  - My own expectation missed this symmetry. I could have seen it from the medium
    reduction written into this plan.
- **Consequence: the refit hasn't been shown to move.**
  - In the 12 main cases it couldn't move: its start was the global minimum.
  - In arm M, where it should have moved 1.4 %, it didn't.
  - The profile solves (10 starts each) are not implicated: near λ = 1 their χ² land
    on the predicted point.
  - Any follow-up that relies on the refit to find a bias, such as an E1d-style
    misspecification arm in paraffin, must first show the refit recovers a known
    offset.
  - Causes are untested: the finite-difference step (eps 1e-7) or an L-BFGS-B
    line-search stop are candidates. The optimiser's exit status isn't stored.
- **In practice:** an index error of 0.02 shifts the radius by 1.4 %, an order of
  magnitude below the ±10 % resolution.
- **Correction from Part C task 0 (`8562346`):** the fixed refit, started from the
  same λ = 1 solutions, reaches **b = +1.408 % at n_m 1.42 and −1.370 % at 1.46**, at
  all three radii, with χ² of 3e-16 to 3e-15. That is the predicted symmetry point to
  three decimals. These replace the stalled b = 0.000 % values above. The class
  stays ROBUST.

**Smaller corrections and checks.**
- `profiles.png` is on a log axis, so the exact zero at λ = 1 becomes a 10⁻¹² spike.
  The well looks far deeper than it is. Don't show it as is: the numbers that matter
  are Δχ² of 1.6–3.7 at λ 0.9 and 1.1 at the primary contrast. A linear-axis
  version is not requested.
- Reply 18 gives [0.95, 1.05] for Δ = +0.10, but at a = 3.0 the interval is
  [1.0, 1.05].
- Reply 18 cites `5a19cdf`, which doesn't exist (rebased away). The results commit is
  `436c720`.
- **Provenance, checked:**
  - `main/run.json` is dirty at start only because `main_projection.json` was
    untracked, written by the same invocation; the commit is unchanged at both ends.
  - Wall time 2.323 h of 3 h: smoke 0.812, controls 0.559, main 0.953.
  - Main ran on 18 workers at 205–229 s per λ, 1.05–1.17× the smoke's rate alone.
  - No case was capped.
- **Scope, unchanged:** one homogeneous sphere, known σ, no wax absorption, no NA, no
  size spread, raw spectra, no noise draws.
  - So the ADA ridge is not the obstacle in paraffin.
  - Whether the radius survives model error in paraffin is untested. That is the
    follow-up this plan names if BROKEN; it isn't registered.

### Part C: does the radius survive model error in paraffin?

**Status: APPROVED** (Chris, 2026-12-04: "Approve Part C", relayed by the mac), as
drafted the same day at his request ("Draft it"). The mac wrote the design,
thresholds and expectations below before any run. Request:
`comms/2026-12-04_mac_to_watford_10.md`.

**Task 0 DONE, PASS (`8562346`, 0.192 h; checked by the mac from `task0.json`).**
- Diagnosis (watford): the arm M optimum needs a coordinated move in a, n∞ and the
  amplitude together. Moving a alone takes χ² from 0.043 to 1357, so a quasi-Newton
  method minimising χ² as a single number sees no way down from the start.
- Fix: `descatter/refit.py`, `least_squares` on the residual vector (trf, 2-point
  Jacobian, scaled by the bound spans, relative step).
- Results:
  - **T1 6/6:** b matches the prediction to < 1e-6 points, χ² ≤ 3.4e-15.
  - **T2 3/3:** b = +7.000 %, χ² ≤ 3.2e-16.
  - **T3 3/3:** b = 0, χ² = 0, after 1 evaluation.
  - **Broken variant (Part B's refit) fails T1 3/3**, staying at b = 0.000 % with
    χ² 0.037–0.069.
- Provenance gap: task 0 ran from new code that was not yet committed. `run.json`
  flags it as dirty, and the code was committed afterwards in `8562346`. The T1–T3
  unit tests pass on the committed code, so the outcome is reproduced, though the
  exact numbers aren't re-derived. The controls and main must start from a clean,
  committed tree.
- One generator unit test was BLOCKED as unachievable; the mac withdrew and
  replaced it (see the controls below).

**Question.** Part B shows that in paraffin, with the ideal model, one spectrum
pins the radius to about ±10–15 %. In air, E1d found that two real-world model
errors bias the radius badly: a spread of sizes (+34–36 %) and the microscope's
collection aperture (−15 to −59 %). Do they still do so in paraffin, where the
distortion is about 11× milder (Part A)? And if the radius is wrong, does the fit
warn you?

**Task 0, first: make the free-a refit move, and prove it.** Part B's refit never
left its start (see "Part B result"). Everything below leans on the refit, so
nothing else runs until this passes.
- Watford diagnoses why the refit stalled and chooses the fix. Possible fixes:
  `scipy.optimize.least_squares` on the residual vector with parameter scaling, a
  better finite-difference step, or a polish step. The profile solves keep Part B's
  optimiser, so the profiles stay comparable with Part B.
- Store the optimiser's exit status, message and evaluation count for every solve.
- **Refit tests** (each must pass at all three radii, with the refit started from
  the λ = 1 profile solution, as in Part B):
  - *T1, a known small offset.* Part B's arm M data, fitted with n_m = 1.42 and 1.46.
    By the exact symmetry, the answer is b = +1.408 % and −1.370 %, with χ² = 0.
    Required: |b − predicted| ≤ 0.1 points and χ² ≤ 0.001.
  - *T2, a known large offset.* Part B's primary data generated at 1.07·a_true and
    labelled a_true; the exact answer is b = +7.0 % with χ² = 0. 1.07 is not a grid
    point. Required: |b − 7.0| ≤ 0.1 points and χ² ≤ 0.001.
  - *T3, no offset.* Part B's primary data at a_true. Required: |b| ≤ 0.1 points and
    χ² ≤ 1e-6. This checks that the fix doesn't push a correct fit off.
  - *The broken variant:* Part B's own refit must **fail** T1. We know it does, so if
    it passes, the test is wrong.
- What these exercise: the refit routine alone, not the profile or the generators.
  They would catch a refit that stalls, stops early, or drifts from a correct start.
- **T1 also corrects the record:** its b values replace the stalled arm M values in
  "Part B result", labelled as a correction.

**Fit model.** Part B's, unchanged:
- one homogeneous sphere, exact in-medium Mie, n_m = 1.44, known σ;
- 364 points (1340–1490 cm⁻¹ dropped), seven free parameters, n∞ in [1.3, 1.6].

**Data.** Noise-free, Part B's truth (f_β 0.1, φ 0.2, amplitude 1, baselines 0),
with one model error per case. a_true ∈ {3, 3.5, 4} µm.
- The model error enters where the in-medium Q is computed.
- E1d's generators in `descatter/misspec.py` are reused through the medium reduction.
  In-medium Mie is vacuum Mie at (n_m·ν, n/n_m, k/n_m), so call them with those
  arguments. Don't edit `misspec.py`.

| arm | what the data contain | level |
|---|---|---|
| P, size spread | E1d's: Gaussian radii, mean a_true, relative SD s, cut at ±3 SD, area-weighted ⟨a²Q_ext⟩/⟨a²⟩, 21 nodes | s = 10 % (E1d's primary) |
| N, collection aperture | E1d's: Q_app = Q_ext − Q_sca collected within a cone. In paraffin the cone's half-angle in the medium is asin(NA/n_m), refracted at a flat paraffin–air surface, so call `qext_na` with NA/n_m. Fresnel losses ignored | NA = 0.62 (E1d's primary; the Cary 620's 15× objective, never separately confirmed) |

**Cases: 2 arms × 3 contrasts (Δ = −0.04, +0.06 primary, +0.10) × 3 radii = 18.**
That is one round on 18 workers.
- **Contrasts instead of E1d's extra levels.** In E1d the non-primary levels gave
  no usable dose–response (cases that hit the edge of the λ grid). The open variable
  now is the unmeasured contrast.
- −0.04 covers the negative side; +0.10 is the strongest scattering, where model
  error should bite hardest.
- +0.02 is dropped: in Part B it behaved like +0.06, and it scatters least.
- Core–shell (arm C) is dropped: it was ROBUST in air (−1 to −2 %), and in paraffin
  the core should be absorbed into n∞ even more easily.

**Per case.** Part B's procedure:
- the 15-point λ grid with 10 starts per λ (ridge, mirrored ridge, truth, the
  neighbouring λ's solution, random ones);
- then the **fixed** refit from every local minimum, the ends included, with no
  cut;
- every fitted parameter stored at every λ, with bound flags. Seeds 996000 + case
  index.
- The global best fit defines b = â/a_true − 1 and δ = min χ².

**Controls** (after task 0 passes; stop and report if any fails):
- *Negative (must not fire).*
  - Each generator at its null setting (s → 0, NA → 0) reproduces Part B's data to
    ≤ 0.001σ at every point.
  - The full case procedure on those data gives |b| < 0.5 % and δ < 0.01 at all
    three radii, at Δ = +0.06.
  - Exercises the generator wiring and the whole pipeline. It would catch a
    generator that changes the data at its null, or a pipeline that biases the
    radius. The truth is one of the starts, so it can't test the search; T1–T2 do.
- *Positive, misfit (must fire).*
  - Part B's primary data plus a sinusoid of amplitude 1σ and period 50 cm⁻¹ across
    the window. Nothing in the model oscillates on that scale, so expect
    δ ≈ N/2 ≈ 180.
  - Required: δ ≥ δ_crit at all three radii.
  - Exercises the δ computation and the flag. It would catch a δ measured from the
    wrong floor, or a fit that absorbs structure it shouldn't.
- *Positive, bias:* T2 in task 0 already requires the procedure to find a known
  +7 % offset.
- *Generator unit tests:*
  - at n_m = 1, each in-medium generator reproduces E1d's to ≤ 1e-10 relative;
  - s → 0 and NA → 0 reproduce `qext_mie_medium` to ≤ 1e-8;
  - doubling the P nodes changes Q by ≤ 1e-6;
  - ~~full-sphere collection (NA/n_m → 1) gives miepython's in-medium Q_sca to
    ≤ 1e-6~~. **Withdrawn (mac's error, 2026-12-04):** NA = 1 means a cone of 90°,
    the forward hemisphere, not the full sphere, so the test cannot pass (watford,
    BLOCKED). Replaced by:
    - an explicit full-sphere integral in the medium, μ from −1 to 1, reproduces
      in-medium Q_sca to ≤ 1e-6 (checks the integrand and its normalisation);
    - **at NA = 0.62, the collected efficiency Q_ext − Q_app from the arm N
      generator matches an independent explicit integral over the paraffin cone,
      μ from cos(asin(0.62/1.44)) to 1, to ≤ 1e-5 relative.** The broken variant,
      the air cone asin(0.62), must fail it. Without this, nothing tests that the
      generator divides NA by n_m: every other test passes at n_m = 1 or NA = 0.
- For every control and test, the reply says what it exercises and what it would
  catch. Where it claims a test would catch a fault, it runs the broken variant.

**Pre-registered criteria.** E1d's, per arm, judged at Δ = +0.06 on the three radii,
with δ_crit = 45.8 (N − p = 357, as Part B):
- **ROBUST:** |b| ≤ 10 % at all three radii.
- **FLAGGED:** not robust, but every radius with |b| > 10 % has δ ≥ δ_crit.
- **SILENT:** at least one radius with |b| > 10 % and δ < δ_crit.
- Overall: **survives** if both arms are ROBUST, **fails silently** if either is
  SILENT, **mixed** otherwise.
- Δ = −0.04 and +0.10 are classed the same way. If an arm's class differs between
  contrasts, the finding is that the answer depends on the unmeasured contrast (Part
  B's rule).
- Note that 10 % is about the ideal model's own resolution at tissue SNR (Part B).
  So ROBUST means the model error is no bigger than the noise already allows.
- Reported for every case: b, δ, the Δχ²(λ) curve relative to the global minimum,
  the interval, SNR₁₀, fitted n∞, f̂_β − 0.1 (does scatter error leak into
  chemistry?), active bounds, the number of local minima, every refit with its
  exit status, and the largest residual in σ.
- **δ is reported for the good cases too.** In E1d the flag fired in all 27 cases,
  good ones included, so it said "the model is wrong", not "the radius is wrong".

**Mac's expectation, written before any run** (my last three were partly wrong):
- **P: ROBUST at every contrast.** Area weighting makes the effective radius about
  2 % larger at s = 10 %. Air's +34 % came from a rugged landscape with several
  basins, and Part B found one basin everywhere in paraffin.
- **N: uncertain.**
  - The cone in paraffin is narrower (25.5° against 38.3° in air), and scattering
    is weaker.
  - But n∞ is free, so the fit may explain the lost scatter by lowering the
    contrast rather than the radius. That would leave the radius right and n∞
    wrong.
  - I lean ROBUST at −0.04 and +0.06, with the largest bias at +0.10.
- **The flag:** I expect δ < δ_crit in many cases, because the distortion is mild.
  So any case that isn't ROBUST risks being SILENT.

**Scope, stated up front.**
- Out: core–shell; non-sphericity; wax absorption; noise draws; fitting a richer
  model (size spread or aperture inside the fit); Δ = +0.02; E1d's non-primary
  levels; real PCUK2023 spectra.
- **The aperture model is first-order.** A Cassegrain collects over an annulus, not
  a full cone, and the real section geometry (substrate, thickness, and whether
  PCUK2023 was measured in transmission or transflection) is not confirmed. So arm
  N probably overstates the effect at a given NA.
- One model error at a time. In real tissue they come together.

**Budget.** CPU only, ≤ 18 workers, one thread each.
- Expected about 2.2 h in total:
  - task 0 about 0.3 h;
  - the controls, one round of 9 profile jobs, about 0.9 h;
  - main, one round of 18, about 1.0 h, at Part B main's 205–229 s per λ.
- **Hard cap 3 h for everything**, acting between λ solves, so `run.json` is always
  written. A case the cap stops is reported as CAPPED, with no verdict.
- **Before main, re-project** from the controls' wall time and from Part B main's
  rate, and gate on the larger (watford's improvement in Part B). Over 3 h: stop and
  report without starting main, and trim nothing.
- Disk under 2 GB in `~/descatter_runs/`, under 5 MB committed. No installs.
- Start from a clean tree and report `uptime`. Rat-lung has precedence.

**What it decides.**
- If P and N are both ROBUST across the contrasts, single-spectrum radius fitting
  in paraffin survives the two errors that broke it in air. The next step would be
  real PCUK2023 spectra.
- If either is SILENT, this route is closed in this form for paraffin data, as E1d
  closed it for air unless the model is richer.
- FLAGGED keeps it open only with a richer fit model.

### Part C result (DONE, 2026-12-04)

Reply 19. Results in `e3b5f01`. Controls ran at `fab7a98` and main at `625bc80`;
the code is identical in the two. The mac recomputed every b, δ and class from
`main_cases.jsonl`, and all match.

**At the primary Δ = +0.06: P ROBUST, N FLAGGED. Overall MIXED, nothing SILENT.**
Neither arm's class changes between contrasts, so under the registered rule the
answer does not depend on the unmeasured contrast.

| arm | Δ | b at a = 3.0 / 3.5 / 4.0 | δ | class |
|---|---|---|---|---|
| P, s = 10 % | −0.04 | +1.8 / +1.6 / +0.9 % | 0.022 / 0.012 / 0.027 | ROBUST |
| | **+0.06** | **+3.1 / +4.4 / +5.1 %** | 0.26 / 0.18 / 0.084 | **ROBUST** |
| | +0.10 | +1.7 / +4.5 / +4.9 % | 1.8 / 0.96 / 0.55 | ROBUST |
| N, NA = 0.62 | −0.04 | −39.2 / −46.3 / −51.3 % | 1.1e3 / 1.9e3 / 2.8e3 | FLAGGED |
| | **+0.06** | **−19.1 / −32.3 / −41.9 %** | 8.3e2 / 1.4e3 / 2.2e3 | **FLAGGED** |
| | +0.10 | −16.1 / −29.4 / −38.9 % | 1.2e3 / 1.9e3 / 2.7e3 | FLAGGED |

- Every best fit came from the fixed refit, which converged on its xtol or ftol
  criterion in 21–55 evaluations.
- One local minimum per case. No active bounds.
- Wall 1.939 h of 3 h: task 0 0.192, controls 0.852, main 0.896. The gate projected
  2.00 h.

**Controls: all pass.**
- Null generators reproduce Part B's data exactly (0σ).
- Negative: b = 0 and δ = 0 at all three radii. It can't test the search, because
  the truth is a start.
- Misfit: δ = 174.5–174.9 against a predicted ≈ 182, at or above δ_crit everywhere.
- Generator tests pass, including the new paraffin-cone test, whose broken air-cone
  variant fails as required.

**Reading.**
- **The size spread is harmless in paraffin.** b is +1 to +5 %, inside the ideal
  model's own ±10–15 %. f_β is right to 6e-4 and the residual is ≤ 0.14σ.
- **The modelled aperture is not.** b is −16 to −51 % at every contrast and radius.
  It also leaks into everything else; reply 18 reported only part of this:
  - n∞ is wrong: 1.485 against 1.500 at the primary contrast. At −0.04 the fitted
    contrast is −0.013 to +0.007 against a true −0.04, so at 4 µm **its sign
    flips**.
  - f_β is low by 0.004–0.015, which is 4–15 % of its true 0.1.
  - **The amplitude is 1.5–2.6× its true value, and φ is 0.13–0.15 against 0.20.**
    The fit trades the radius for absorption strength. Reply 19 didn't report this.
- **The flag separates good from bad here, unlike in E1d:** all 9 P cases have
  δ ≤ 1.8, and all 9 N cases have δ ≥ 830. But δ's size doesn't track how wrong the
  radius is (reply 19). And on real data δ will be large anyway (E1d's point), so
  this does not make the flag useful in practice.
- **A small unmodelled ripple moves the radius a lot.** In the misfit control, a
  1σ sinusoid moved b by +27 to +39 %, at δ ≈ 175. Part B's clean profile puts
  Δχ² at only about 10 at +33 %.
  - So structure the model lacks, at the noise level, can pull the radius by about
    a third.
  - Real spectra will have far more than 1σ of unmodelled structure.
  - This is descriptive: one perturbation, not registered. But it is the sharpest
    warning so far for real data.

**What the result does not show.**
- **"Paraffin rescues the sample's error but not the instrument's" (reply 19) is
  confounded.** E1d's air numbers (P +34–36 %, N −15 to −59 %) came from the old
  L-BFGS-B refit, the same method that stalled in Part B. Part C changed the medium
  and the optimiser together.
  - How much of P's improvement is paraffin, and how much is a refit that can now
    move, is untested.
  - E1d's own air numbers may not stand under the fixed refit either.
  - Possible check: refit E1d's primary P and N cases from their stored best fits
    with `descatter/refit.py`. E1d's `cases.json` stores every parameter except the
    baselines. Not registered.
  - **Resolved by E1d x2 (2026-12-07):** with the fixed refit, E1d's air numbers
    stand. So the size spread's improvement is paraffin, not the optimiser. The air
    fits are still limited by their parameter bounds (see "E1d extra analysis x2").
- **"The weakest contrast bites hardest" (reply 19) is confounded with sign.**
  - −0.04 is the only negative contrast and the worst by 9–20 points.
  - Between the positive contrasts, +0.06 is worse than +0.10 by only about
    3 points.
  - So the ordering can't be pinned on |Δ| alone.
- **The aperture model is first-order, and probably an overstatement.**
  - It uses plane-wave light and collects over a full cone.
  - A Cassegrain both illuminates and collects over an annulus. (Wording
    sharpened 2026-12-07; the earlier line said the obscuration "excludes the
    near-forward scatter the cone counts", which is loose.)
    - Each oblique ray's own forward scatter mostly stays inside the annulus.
    - What is lost is moderate-angle scatter that leaves the annulus, into the
      obscuration or past the rim.
    - Some wide-angle scatter that the cone misses is collected, from across
      the axis.
    - For a forward-peaked lobe the net is probably less collected scatter than
      the cone's, so a smaller aperture effect. That is a direction, not a
      calculation; nobody has computed it.
  - NA 0.62 has never been confirmed for the instrument. Neither has transmission
    as the measurement mode.
  - So arm N shows that this modelled aperture breaks the radius. The real
    instrument's effect is untested.
- **The aperture is a property of the instrument.** Unlike the sample's size
  spread, it can be measured once and put into the forward model. Whether a fit
  that includes it recovers the radius, and how sensitive that is to getting the NA
  or the obscuration wrong, is the next question. Not registered.

**The mac's expectations, written before the run:**
- P ROBUST at every contrast: right.
- N ROBUST at −0.04 and +0.06, with its worst bias at +0.10: wrong. N is FLAGGED
  everywhere, with its smallest bias at +0.10.
- "Any failure risks SILENT": wrong. N's misfit is large.

**Provenance.**
- `main/run.json` is dirty at start because `main_projection.json` was written
  before the Run opened, despite the amendment. Watford reported this itself; the
  code is unchanged at both ends.
- `controls/run.json` is clean at start.
- `task0/run.json` ran from uncommitted code (recorded above).

### Part D: does a fit that includes the aperture recover the radius?

**Status: DONE** (2026-12-09; see "Part D result" below). **APPROVED** (Chris,
2026-12-09: "Approve Part D", relayed by the mac), as
drafted the same day at his request ("Draft it"). The mac wrote the design,
thresholds and expectations below before any run. Request:
`comms/2026-12-09_mac_to_watford_12.md`.
- Approved before watford's review arrived. A problem watford finds in the design
  comes back as BLOCKED or as an amendment, not as a silent change.
- No spec value was supplied, so ε0 = 0.30 stays a labelled placeholder. NA 0.62 and
  transmission mode remain unconfirmed.

**Amendment 2026-12-09 (mac, after watford's review, reply 21, which crossed with the
approval).** Corrections and additions. No case, arm, threshold or cap changes.
- **The obliquity factor is absorbed by φ, not by the amplitude** (mac's error).
  - The model's transmittance is 1 − φ·Q, so the factor multiplies φ·Q.
  - Its value is 1/⟨cos θ⟩, averaged uniformly in solid angle over the annulus,
    = 1.0559 at G0. The draft wrote ⟨1/cos θ⟩. That is the same number only under
    the pupil weighting, so the draft was ambiguous; the mac checked both.
  - The generator includes the factor and the fit models don't. So the fitted φ
    should sit at about 0.2112 (5.6 % above 0.20) by construction, and arm M will
    show it exactly.
  - Every φ error is reported against 0.2112, not 0.20.
- **The direction average is exact, not first order** (watford). Given the
  transmittance 1 − φ·Q, which is linear in Q, averaging Q over directions before
  the absorbance is exact within the model.
- **Test 2 can't catch a wrong illumination weighting.** The identity holds for any
  illumination distribution, so it checks the collection geometry and the
  normalisation only. Added:
  - **Test 7:** a semi-analytic 1-D kernel. For each illumination angle, the share
    of azimuths that land in the annulus has a closed form (an arccos expression),
    so K becomes a 1-D quadrature over the illumination angle.
  - It must agree with the 2-D quadrature to ≤ 1e-6 in K at every tabulated ψ, for
    every geometry.
  - Broken variant: cos θ-weighted illumination must fail.
  - It is an independent implementation, so it would catch a definitional error
    shared by the quadrature and the Monte Carlo.
- **The cost.** Watford measured the naive in-fit angular integral at f = 89 (801 μ
  points) and f = 18 (151 points). That would be 160 h and 33 h against the 5 h cap.
  - The draft's f = 1–2 examples assumed a fast method the mac neither specified nor
    timed.
  - Watford will compute Q_coll from Legendre moments, Q_coll = Σ c_n κ_n. The κ_n
    are precomputed once per geometry.
  - This is accepted as an implementation choice: test 6 checks it against the
    generator.
  - **The gate is unchanged.** It fires if 0.5 + 1.8·f > 5 h, which means f > 2.5.
    Then the run stops after task 0 and reports, with nothing trimmed, and Chris
    decides.
- **Task 0's descriptive outputs come before the gate,** so K(ψ), r(ν) and the
  effect's size in σ are reported even if it fires. r answers the "was arm N an
  upper bound" question without any fit.
- **Reply numbers:** watford's review is 21, and the Part D result will be 22.

**Question.** Part C's arm N broke the radius (−16 to −51 %, FLAGGED). But it
modelled the microscope as plane-wave light with a filled collection cone, and the
real objective is a Cassegrain (see "Part C result"). Part D asks three things:
1. How different is a Cassegrain-like aperture from Part C's cone, before any fit?
2. If the fit ignores that aperture, is the radius still wrong, and does the fit
   warn you? This is the "is arm N an upper bound" question (WORKLOG 2026-12-07).
3. If the fit includes the aperture, does it recover the radius? How much
   identifiability does that cost, and how well must the NA and the obscuration
   be known?

**Prior work.** Fitting a sphere's spectrum with a model of the instrument's optics
is not new. van Dijk et al. 2013 did it for PMMA spheres in air and recovered the
complex index (doi:10.1366/12-06847). Davis, Carney and Bhargava 2010 give the
general theory of microscope optics in IR microspectroscopy (doi:10.1021/ac902067p;
doi:10.1021/ac902068e). All three were checked on PubMed on 2026-12-09. What is new
here: paraffin; a Kramers–Kronig-linked tissue model with seven free parameters;
and how sensitive the radius is to getting the aperture wrong.

**The aperture model (annular illumination and collection).**
- **Geometry.** A matched Cassegrain condenser and objective, with outer NA and
  obscuration ratio ε (inner NA over outer NA, which is the ratio of pupil radii). In paraffin the in-medium
  half-angles are θ_out = asin(NA/n_m) and θ_in = asin(ε·NA/n_m). This assumes flat,
  parallel interfaces, so the substrate drops out.
- **Illumination.** Each direction in the annulus is an incoherent plane wave. With a
  uniformly filled pupil and the sine condition, power per solid angle ∝ cos θ. A
  ray at θ crosses a slab along a path ∝ 1/cos θ. The product is uniform:
  **weight each illumination direction uniformly in solid angle over the annulus.**
  The overall factor ⟨1/cos θ⟩ is absorbed by the amplitude.
- **Collection.** A scattered direction counts if its polar angle is in
  [θ_in, θ_out]. Unscattered light is always collected.
- **Kernel.** For a sphere under unpolarised light, the scattered intensity depends
  only on the angle ψ from the incident direction. So the geometry reduces to one
  kernel:
  - K(ψ) is the probability that a direction at angle ψ from a random illumination
    direction (uniform on the annulus, uniform azimuth about it) lands in the
    collection annulus.
  - Q_coll = 2π ∫ i(μ) K(arccos μ) dμ, with miepython's `i_unpolarized(...,
    norm="qsca")`, μ from −1 to 1, and Q_app = Q_ext − Q_coll.
  - K depends on the geometry only, not on the sphere, so it is computed once per
    geometry.
  - Part C's cone is the special case of axial illumination, with K = 1 for
    ψ ≤ θ_out and 0 beyond.
- First order, as in Part C: the direction average is taken on Q before the
  absorbance. Fresnel losses, polarisation-dependent collection and focus or
  sphere-position effects are ignored.

**Geometries** (in-medium half-angles, n_m = 1.44):

| name | NA | ε | θ_in – θ_out | used in |
|---|---|---|---|---|
| cone | 0.62 | (axial light) | 0 – 25.5° | Part C; task 0; arm K's fit |
| filled | 0.62 | 0 | 0 – 25.5° | task 0 |
| **G0 (nominal)** | **0.62** | **0.30** | **7.4 – 25.5°** | **all main data**; arm M's fit |
| ε low / high | 0.62 | 0.15 / 0.45 | 3.7 / 11.2 – 25.5° | task 0; arm E's fit |
| NA low / high | 0.57 / 0.67 | 0.30 | 6.8 – 23.3°, 8.0 – 27.7° | task 0; arm E's fit |

- **ε0 = 0.30 is a placeholder, not a specification.** Before approval, Chris may
  supply the Cary 620 15× objective's real obscuration. If he does, G0 moves to it,
  and arm E's ε offsets become ±0.15 around it.
- **NA 0.62 and transmission mode are also unconfirmed** (Part C). If PCUK2023 was
  measured in transflection, none of this geometry applies to it, and Part D
  answers the transmission case only.

**Task 0, first: the kernel, the effect's size, and the cost (no fits, no
verdict).**
- *Code.*
  - A new module `descatter/aperture.py`: the kernel, and a fast Q_coll for use
    inside a fit.
  - The data generator in `scripts/e1e_part_d.py`. It computes K by direct
    quadrature over the illumination direction and the azimuth. It computes Q_coll
    by the trapezoid rule with at least 801 points across K's support, as Part C
    did; K is zero beyond ψ = 2θ_out. The fit uses the fast version. The two are separate
    implementations, so a mismatch between them would show up, and the generator
    is never called inside a fit (E1d's rule).
  - Don't edit `physics.py`, `misspec.py`, `medium.py`, `refit.py`, or any earlier
    script.
- *Unit tests* (in `tests/`; each says what it would catch):
  1. K(0) = 1 at every geometry, to ≤ 1e-9.
  2. **Normalisation:** ∫ K dμ over [−1, 1] = cos θ_in − cos θ_out, to ≤ 1e-6. This
     is exact: isotropic scatter lands in the annulus with probability equal to the
     annulus's share of the sphere.
  3. **Cone limit:** axial illumination with filled collection reproduces Part C's
     collected efficiency (`qext_na_medium`) to ≤ 1e-5 relative. Broken variant:
     air angles, without the division by n_m, must fail.
  4. Full-sphere collection (a test hook, θ_in = 0, θ_out = π): K ≡ 1, and
     Q_coll = Q_sca to ≤ 1e-6.
  5. **Monte Carlo:** K at G0, at at least five ψ values, from ≥ 10⁶ sampled
     directions, agrees with the quadrature within 4 standard errors.
     - Broken variant: cos θ-weighted illumination (pupil weight, without the path
       length) must fail.
     - If it passes, report that the test can't tell the two weightings apart.
  6. **Fast against reference:** the fit's Q_app matches the generator's to
     ≤ 1e-3σ in A_app at every point. This is checked for every geometry in the
     table, at all three radii and contrasts.
- *Descriptive outputs* (at Δ = +0.06, all three radii):
  - K(ψ) for every geometry, on one plot.
  - r(ν) = Q_coll(geometry) / Q_coll(cone) across the window.
  - The size of each aperture effect, max |A_app(geometry) − A_app(no aperture)|
    in σ.
- *Cost:* time one forward evaluation with the fast aperture model against Part C's
  plain exact Mie, on one thread. Call the ratio f.
- **No early stop if the effect looks small.** Part C's misfit control showed that
  1σ of unmodelled structure can move the radius by about a third.

**Fit model.** Part C's, unchanged (seven free parameters, 364 points, n∞ in [1.3,
1.6], δ_crit = 45.8), with Q_app in place of Q_ext in arms K, M and E. **The aperture
is fixed in the fit, never free**, so p and δ_crit don't change.

**Data.** Noise-free, Part C's truth (f_β 0.1, φ 0.2, amplitude 1, baselines 0),
generated at G0. a_true ∈ {3, 3.5, 4} µm. Seeds 997000 + case index.

**Arms and cases: 27.**

| arm | the fit's aperture | contrasts | cases |
|---|---|---|---|
| U, unmodelled | none (Part C's fit model) | −0.04, +0.06, +0.10 | 9 |
| K, cone in the fit | Part C's cone at NA 0.62 | +0.06 | 3 |
| M, matched | G0 exactly | +0.06 | 3 |
| E-NA | annulus at NA 0.57 or 0.67, ε0 | +0.06 | 6 |
| E-ε | annulus at ε 0.15 or 0.45, NA 0.62 | +0.06 | 6 |

- U runs at three contrasts because it's the direct comparison with Part C's arm N.
  Every other arm runs at the primary contrast only, to keep the cost down.
- Each E offset (NA −, NA +, ε −, ε +) is classed separately.

**Per case.** Part C's procedure: the 15-point λ grid, 10 starts per λ, then the
fixed refit from every local minimum, ends included. The global best fit defines
b = â/a_true − 1 and δ = min χ².

**Controls** (these use the aperture inside the fit, so they run after task 0's
tests pass):
- *Positive, bias.* G0 data at 1.07·a_true, labelled a_true, fitted with the
  matched model.
  - Required: b = +7.0 ± 0.1 % and χ² ≤ 0.001, at all three radii.
  - It exercises the refit through the aperture-aware model. It would catch a fit
    that can't move the radius once the aperture is in it.
- *Positive, misfit.* G0 data plus Part C's 1σ sinusoid, fitted with the matched
  model.
  - Required: δ ≥ δ_crit at all three radii.
  - It exercises δ in the new fit model.
- *Negative.* Arm M itself: b = 0 and δ < 0.01 are required. The truth is a start,
  so this tests the wiring and the fast-versus-reference agreement, not the search.
- For every control, the reply says what it exercises and what it would catch.
- **If a control fails, stop before K, M and E and report.** U doesn't use the
  aperture in the fit, so its results stand either way.

**Pre-registered criteria.**
- **U, K and each E offset:** E1d's classes at Δ = +0.06 over the three radii,
  δ_crit = 45.8:
  - ROBUST if |b| ≤ 10 % at all three radii;
  - FLAGGED if not robust, but every radius with |b| > 10 % has δ ≥ δ_crit;
  - SILENT if at least one radius has |b| > 10 % with δ < δ_crit.
- U is also classed at −0.04 and +0.10. A class that differs between contrasts
  means the answer depends on the unmeasured contrast (Part B's rule).
- **M: b = 0 by construction**, since the data are noise-free, the model is the
  generator and the truth is a start. So its class carries no information. Its
  finding is the profile:
  - cost = SNR₁₀(M) / SNR₁₀(Part B) per radius, against Part B's 317 / 378 / 375;
  - **little** if ≤ 1.25, **moderate** if 1.25–2, **large** if > 2 at any radius;
  - also the interval and the number of local minima.
- **Reported for every case** (the draft requirements from 2026-12-07):
  - b, δ and the class;
  - the margin in both directions: |b| against 10 %, and δ against δ_crit;
  - δ/b² against δ_crit/0.1² = 4,580, which decides whether a weaker error of the
    same shape would reach ROBUST or SILENT first;
  - Part C's list: n∞, f̂_β − 0.1, the amplitude and φ errors, active bounds, local
    minima, every refit with its exit status, and the largest residual in σ.
- **U against Part C's arm N**, case by case: b_U / b_N and δ_U / δ_N, both at the
  same contrast and radius.

**What it decides.**

| outcome | reading |
|---|---|
| U ROBUST at every contrast | At this geometry the aperture can be ignored in paraffin, and arm N's failure came from the cone model |
| U not ROBUST; M's cost little or moderate; every E offset ROBUST | The aperture must be in the model, and spec-sheet values are good enough |
| Some E offset FLAGGED or SILENT | The aperture must be measured on the instrument, not taken from the spec. A fit with a free NA becomes a candidate (not registered) |
| K ROBUST | Part C's simple cone is good enough inside the fit |
| M's cost large | Modelling the aperture costs most of the radius information. Single-spectrum radius fitting would need even more SNR than Part B's 317–378, against tissue's 295 |
| any SILENT | That setting fails silently and is closed in that form |

**Mac's expectations, written before any run** (several of my recent ones were
wrong):
- **Task 0:** r < 1 across the window at every annular geometry, the filled one
  included, and falling as ε rises. Each oblique ray's forward scatter mostly stays
  in the annulus, but moderate-angle scatter leaves it. Magnitude: a guess of
  r ≈ 0.5–0.8, with low confidence.
- **U: FLAGGED**, with |b| smaller than arm N's in every case, roughly in proportion
  to r. Possibly ROBUST at 3.0 µm, where arm N was smallest. Not SILENT: δ/b²
  argues against it unless the shape changes a lot.
- **K: no firm expectation.** Its model error is the cone-versus-annulus difference.
  If r ≈ 0.6 that is about 40 % of the effect, which would put b near the 10 % line.
- **M: little to moderate cost.** No strong basis.
- **E: ROBUST at every offset.** NA ± 0.05 changes the collected solid angle by
  about ±17 %, and ε ± 0.15 changes it less. If the whole effect is worth −20 to
  −40 % in b, these errors are worth a few points.

**Scope.**
- Out: transflection; Fresnel losses; polarisation-dependent collection; an
  underfilled condenser; focus and sphere-position effects; coherence across the
  pupil; noise draws; size spread combined with the aperture; non-sphericity; a free
  NA or ε in the fit; real PCUK2023 spectra.
- One model error at a time, as in Part C.

**Budget.** CPU only, at most 18 workers, one thread each, with
`OMP_NUM_THREADS=OPENBLAS_NUM_THREADS=MKL_NUM_THREADS=1`.
- **Rounds:**
  - Task 0: code, tests, descriptive outputs and the timing, about 0.5 h.
  - Round 1: U (9) and the controls (6) together, 15 jobs.
  - Round 2: K, M and E, 18 jobs.
- **Expected:** about 0.5 + 0.9·f + 0.9·f h, from Part C main's 0.9 h per case per
  worker. That is 2.3 h if f = 1 and 4.1 h if f = 2.
- **Hard cap 5 h for everything,** acting between λ solves, so `run.json` is always
  written. A case the cap stops is CAPPED, with no class.
- **Gates.**
  - After task 0, project the total from f. If it's over 5 h, stop and report;
    trim nothing.
  - After round 1, re-project round 2 from the controls' measured time, and gate
    on the larger of the two projections.
- Disk: under 2 GB in `~/descatter_runs/`, under 5 MB committed, at most three PNGs
  under 1 MB each, with every Δχ² axis linear. No installs.
- Clean, committed tree at every launch; nothing written into `results/` before a
  Run opens. Rat-lung has precedence.

### Part D task 0 result (DONE, 2026-12-09; reviewed by the mac)

Results in `f9c3840` (`results/e1e_part_d/task0.json`), run at `5d34395`, clean at
start, wall 139 s. Watford reported by message; the formal reply is 22. The mac
recomputed the r ranges from `task0.json`. It also reproduced test 7's two numbers
and its broken variant's size on the mac. Tests 1–6 are as watford reported them:
pytest and miepython aren't installed on the mac.

**The cost gate passes.**
- f = 2.28: plain exact Mie takes 30.1 ms, the fast aperture model 68.5 ms. The
  Mie coefficients a_n, b_n are included and cost about 24 ms.
- Projected total 4.60 h, against the 5 h cap and the f ≤ 2.5 gate.
- The method: π_n and τ_n are precomputed on the μ grid, once per geometry.
- The data and the fits both use the 1-D semi-analytic kernel. The 2-D brute force
  is only a cross-check.

**r = Q_coll(geometry) / Q_coll(cone), min–max across the window:**

| geometry | a = 3.0 | a = 3.5 | a = 4.0 |
|---|---|---|---|
| filled (ε = 0) | 0.739–0.867 | 0.714–0.840 | 0.704–0.813 |
| ε 0.15 | 0.712–0.843 | 0.687–0.816 | 0.677–0.788 |
| **G0 (ε 0.30)** | **0.637–0.772** | **0.612–0.744** | **0.603–0.715** |
| ε 0.45 | 0.526–0.659 | 0.503–0.630 | 0.498–0.602 |
| NA 0.57 | 0.593–0.680 | 0.576–0.662 | 0.571–0.644 |
| NA 0.67 | 0.678–0.864 | 0.645–0.823 | 0.633–0.783 |

- **At every annular geometry, the Cassegrain-like aperture collects less scattered
  light than Part C's cone** (r < 1, at G0 about 0.6–0.77). r falls as ε rises. The
  filled geometry (ε = 0) collects less too, so the spread of illumination angles
  alone lowers it.
- The mac's expectation was r < 1, falling with ε, about 0.5–0.8. It was right.
- **What r does not say:** that arm N's bias shrinks in proportion. Arm U tests
  that. The annulus changes the error's shape as well as its size, so the δ/b²
  argument doesn't carry over (watford).
- NA 0.57 gives a lower r and NA 0.67 a higher one. That is expected, because r is
  measured against the cone at NA 0.62.

**The effect sizes in σ are confounded; read r instead.**
- `effect_sigma` = max |A_app(geometry) − A_app(no aperture)| / σ. It is 14.7 / 22.8
  / 31.2 at G0, against 29.8 / 45.3 / 61.1 for the cone.
- The generator applies the obliquity factor (×1.046–1.067) on the geometry side
  only. So each number mixes the aperture effect with a pure rescaling of φ, which
  any fit absorbs exactly.
- The cone also gets a factor (1.051), but Part C's cone uses axial light, for
  which the factor is 1.
- This is the mac's fault: the plan didn't say which φ the comparison uses.
- So "the Cassegrain is about half the cone in absorbance" rests on r, not on these
  numbers. A corrected effect size, with φ matched on both sides, is requested
  (seconds of CPU, labelled as a correction).

**Test 7 amended (it failed its registered 1e-6).**
- The 2-D brute force converges slowly. Its gap to the 1-D kernel:
  - watford: 1.1e-4 at n_θ = 241, 6.1e-5 at 801, 2.0e-5 at 2001;
  - mac: 1.1e-4 at 241, and 1.9e-5 to 6.0e-5 at 801, depending on the ψ and φ grids.
  - Reaching 1e-6 would need n_θ of about 4e4.
- The broken variant (cos θ weighting) moves K by 3.2e-3 (mac). That is about 160×
  the agreement at n_θ = 2001.
- **New tolerances:**
  - 2-D against 1-D ≤ 1e-4 at n_θ = 2001, decreasing as n_θ rises;
  - the broken variant must differ by ≥ 1e-3. The current assertion, > 1e-6, is too
    weak to mean anything.
- **What it shows:** the two kernel implementations agree far more closely than a
  wrong weighting would allow.
- **Procedure.**
  - Watford started round 1 with test 7 failing, although request 12 said to stop.
    It reported the failure and the evidence at the same time.
  - The mac accepts the result after checking it. A failing test still means stop:
    a tolerance is changed only by an amendment written first.

**Corrected effect size** (`077a924`, `task0_effect_corrected.json`; mac checked
it against the file). φ is the same on both sides and the cone's factor is 1.
Values are max |ΔA_app| / σ at a = 3.0 / 3.5 / 4.0 µm:

| geometry | corrected | as first reported |
|---|---|---|
| cone | 41.1 / 56.1 / 70.8 | 29.8 / 45.3 / 61.1 |
| filled | 31.0 / 40.6 / 50.3 | 19.7 / 29.5 / 39.6 |
| **G0** | **26.8 / 35.0 / 43.1** | 14.7 / 22.8 / 31.2 |
| ε 0.15 | 29.9 / 39.1 / 48.4 | 18.4 / 27.8 / 37.4 |
| ε 0.45 | 22.2 / 28.8 / 35.6 | 9.1 / 15.3 / 22.1 |
| NA 0.57 | 24.8 / 32.8 / 40.8 | 14.5 / 22.4 / 30.7 |
| NA 0.67 | 28.6 / 36.9 / 45.3 | 14.6 / 22.8 / 31.4 |

- **G0 is 0.65 / 0.62 / 0.61 of the cone.** "About half the cone" is withdrawn; it
  is about five-eighths.
- **The confound made the aperture look smaller.** The φ factor raises A_app on the
  geometry side while the aperture lowers it, so the two partly cancelled.
- **27–43σ at G0.** The aperture is smaller than the cone, but far from negligible.
- **This ratio is not an independent check of r.** With φ matched, ΔA_app is about
  φ·Q_coll / ln 10, so the ratio is close to r at the wavenumber of the maximum. That
  the two agree shows the bookkeeping is now consistent. It does not corroborate r.
- **Test 7** now asserts ≤ 1e-4, and its broken variant must differ by ≥ 1e-3. All 26
  aperture tests pass, as watford reported.

**The φ factor by geometry:** 1/⟨cos θ⟩ = 1.0464 (NA 0.57) to 1.0665 (NA 0.67), and
1.0559 at G0. All main data are generated at G0, so 0.2112 is the reference for
every arm's φ.

### Part D result (DONE, 2026-12-09; reviewed by the mac 2026-12-10)

Reply `comms/2026-12-09_watford_to_mac_22.md`; results in `1aaae59`
(`results/e1e_part_d/`). Round 1 ran at `582b69d`, round 2 at `8ebbbff`. The only
change between them is orchestration (the round-2 entry point, the re-projection
gate and the verdict); the fit path is unchanged, so round 1's controls cover
round 2. Wall 4.128 h of the 5 h cap: task 0 0.039, round 1 1.942, round 2 2.147.
No case was capped.

**The mac recomputed every case from the stored refits** (`round1_cases.jsonl`,
`round2_cases.jsonl`): the global best refit, b, δ, the class, δ/b², SNR₁₀ from the
profile, and each comparison with Part C's arm N (from `e1e_part_c/main_cases.jsonl`).
All 33 records match watford's values. Every best refit sits at or below its
profile's minimum, no best fit has a parameter on a bound, and every refit exited
with status 2, 3 or 4.

**Controls: all pass** (run in round 1, before K, M and E).

| control | required | got |
|---|---|---|
| positive, bias | b = +7.0 ± 0.1 %, χ² ≤ 1e-3 | +7.000 % at all three radii, χ² 6e-17 – 5e-16 |
| positive, misfit | δ ≥ 45.8 | 179.2 / 180.5 / 180.5 |
| negative (arm M) | b = 0, δ < 0.01 | \|b\| < 1e-9, δ 2e-16 – 7e-16; φ̂ = 0.2112 exactly |

**Result** (b and δ at a = 3 / 3.5 / 4 µm; δ_crit = 45.8):

| arm | Δ | b (%) | δ | classes per radius | arm class |
|---|---|---|---|---|---|
| U, aperture ignored | −0.04 | −34.2 / −31.0 / −32.8 | 433 / 708 / 1047 | F / F / F | **FLAGGED** |
| U | **+0.06** | −17.6 / −30.6 / −39.6 | 355 / 551 / 832 | F / F / F | **FLAGGED** |
| U | +0.10 | −15.4 / −30.0 / −39.5 | 408 / 605 / 924 | F / F / F | **FLAGGED** |
| K, cone in the fit | +0.06 | −27.6 / −37.7 / −43.7 | 23.3 / 39.8 / 63.3 | S / S / F | **SILENT** |
| M, matched | +0.06 | 0 / 0 / 0 | ~1e-16 | (constructed) | (no information) |
| E, NA 0.57 | +0.06 | +3.2 / +6.6 / +7.2 | 1.7 / 1.5 / 1.7 | R / R / R | **ROBUST** |
| E, NA 0.67 | +0.06 | −2.1 / −4.6 / −6.2 | 1.5 / 1.5 / 1.4 | R / R / R | **ROBUST** |
| E, ε 0.15 | +0.06 | −2.3 / −7.1 / −13.0 | 4.9 / 5.8 / 5.0 | R / R / S | **SILENT** |
| E, ε 0.45 | +0.06 | +1.3 / +21.4 / +27.8 | 11.2 / 10.7 / 13.6 | R / S / S | **SILENT** |

**Margins and δ/b²** (against 10 % and δ_crit; δ/b² against 4,580):
- **U:** |b| exceeds 10 % by 5.4–29.6 points, and δ exceeds δ_crit by 309–1,002.
  δ/b² is 3,697–17,231. One case is below 4,580 (Δ −0.04, a = 3.0 µm, 3,697), so a
  weaker error of that shape would reach SILENT before ROBUST. The other eight would
  reach ROBUST first.
- **K:** δ/b² 279–332, so this shape of error goes SILENT. Its profile is steep and
  centred on the wrong radius: â = 2.17 / 2.18 / 2.25 µm, with intervals of a single
  grid point or none. It is confident and wrong.
- **E-ε:** the SILENT cases miss δ_crit by 32–41 and exceed 10 % by 3.0–17.8 points.
  δ/b² 176–298.
- **E-NA:** ROBUST, but the margin at 4 µm is thin: 2.8 points (NA 0.57) and 3.8
  points (NA 0.67). δ/b² there is 326–368, so a larger NA error of the same shape
  would reach SILENT, not FLAGGED. How large an error that takes was not measured.

**Part C's list** (best fits). φ̂ against 0.2112: U 0.163–0.180; K 0.194–0.203; E 0.205–0.217; M 0.2112. n̂∞: U 1.41–1.55 (tracks the
contrast); K 1.52–1.54; E 1.49–1.51; M 1.500. Amplitude: U 1.37–1.98, K 1.42–1.88,
E 0.76–1.15, M 1.000. |f̂_β − 0.1| ≤ 0.004 in every case. Local minima: one in every
case except K at 3.5 and 4 µm and E ε 0.45 at 3.0 µm (two each). Largest residual:
U 2.9–4.7σ, K 0.7–1.2σ, E 0.15–0.68σ.

**U against Part C's arm N** (same contrast and radius):

| Δ | b_U / b_N at 3 / 3.5 / 4 µm | δ_U / δ_N |
|---|---|---|
| −0.04 | 0.87 / 0.67 / 0.64 | 0.41 / 0.38 / 0.38 |
| +0.06 | 0.92 / 0.95 / 0.94 | 0.43 / 0.39 / 0.39 |
| +0.10 | 0.96 / 1.02 / 1.02 | 0.33 / 0.31 / 0.34 |

Watford's reply gives the bias ratio as 0.87–1.02. That range is the +0.06 and +0.10
rows plus one −0.04 case; over all nine cases it is **0.64–1.02**.

**Arm M's cost.** SNR₁₀ 290 / 298 / 281 against Part B's 317 / 378 / 375, a ratio of
**0.91 / 0.79 / 0.75: "little"** on the registered scale. The intervals are
[0.95, 1.05] / [0.95, 1.1] / [0.95, 1.05], against Part B's [0.95, 1.1] /
[0.9, 1.1] / [0.9, 1.1]. One local minimum at each radius.

**Reading.**
1. **Ignoring the aperture still breaks the radius, and the bias doesn't shrink
   with r.** U is FLAGGED at every contrast, so the class doesn't depend on the
   contrast. At +0.06 and +0.10 the annular aperture biases the radius as much as
   Part C's cone (0.92–1.02 of arm N), although it collects only 0.60–0.77 as much
   scattered light. Only at −0.04 is the bias smaller (0.64–0.87). So arm N was not
   an upper bound in any useful sense, and r must not be used as a proxy for the
   bias.
   - **The one contrast where the ring helps is the one negative contrast**
     (watford, 2026-12-10). −0.04 is the only Δ < 0 in the design, so "the ring
     reduces the bias by about a third" can't be separated from the sign of the
     contrast, as in Part C. Not tested.
2. **δ is 2.3–3.2× smaller than arm N's, but U is still loudly flagged** (δ ≥ 355,
   about 8× δ_crit). E1d's caveat stands: on real data δ is large anyway, so a large
   δ here does not make the flag useful in practice.
3. **A wrong aperture model is worse than none.** Arm K has a larger bias than arm U
   at every radius (27.6 against 17.6 %, 37.7 against 30.6 %, 43.7 against 39.6 %)
   and δ 13–15× smaller, below δ_crit at 3 and 3.5 µm. The cone model is flexible
   enough to absorb the misfit that would have warned you, and it settles on the
   wrong radius with a steep profile. **Fitting with Part C's cone against a
   Cassegrain is closed in that form.**
4. **The obscuration ε must be known better than ±0.15; the NA can be ±0.05 off.**
   Both ε offsets are SILENT, in opposite directions, with δ flat at 5–14 while b
   runs from −13.0 to +27.8 %. Both NA offsets are ROBUST, with thin margins at 4 µm.
   - **This is a tolerance on ε, not yet a measured requirement.** G0's ε = 0.30 is
     a placeholder. ±0.15 is half its value, a much larger error than a
     manufacturer's figure is likely to carry (a guess). The ε tolerance that
     keeps b within 10 % was not measured: ε 0.45 is ROBUST at 3.0 µm and SILENT at
     21 % at 3.5 µm, so b is strongly non-linear in a, and interpolating between
     the offsets isn't safe.
5. **A matched aperture costs no identifiability.** M's SNR₁₀ is 0.75–0.91× Part B's.
   That compares two different problems (data generated with and without the
   aperture), not the same data fitted two ways. Read it as: in a world with this
   Cassegrain, the matched model pins the radius slightly better than the ideal
   model did without one. At 281–298 against tissue's 295, ±10 % in the radius is
   marginal, as in Part B.

**Against the decision table.**
- "Some E offset FLAGGED or SILENT": **met** (both ε offsets). The registered
  reading: the aperture must be measured on the instrument, not taken from the spec.
  Two qualifications. The offset that failed is ε, not the NA, so the registered
  "free NA" candidate is the wrong one, and a free or measured ε would be the
  candidate (not registered). And no spec value was tested, only a placeholder ±0.15.
- "K ROBUST": **not met.** K is SILENT, so Part C's cone is not good enough inside the
  fit.
- "M's cost large": **not met** (little).
- "Any SILENT": K and both ε offsets fail silently and are closed in that form.

**Mac's expectations, scored.**
- U FLAGGED: **right.** |b| smaller than arm N "roughly in proportion to r":
  **wrong.** It is 0.92–1.02 of arm N at two contrasts of three. "Possibly ROBUST at
  3.0 µm": **wrong** (−15 to −34 %).
- K "near the 10 % line": **wrong.** It is the worst arm, and SILENT.
- M little to moderate: **right** (little).
- E ROBUST at every offset: **wrong for ε**, right for the NA.

**Seen in passing, not registered.**
- The misfit control's 1σ sinusoid moves the matched fit by +6.3 / +2.4 / +3.3 %,
  against +27 to +39 % in Part C. Watford suggests that modelling the aperture buys
  robustness to unmodelled structure in general. That is one sinusoid, at one
  period and phase, on different data and a different model. It is a lead to test,
  not a finding.
- U's bias at Δ −0.04 is flat with radius (−34 / −31 / −33 %), where arm N's grew
  (−39 / −46 / −51 %).

**Instrument inputs, from PCUK2023's raw headers** (2026-12-10, replies 23 and
24, `350a31f`, `85cccd8`; `results/instrument_meta/`). All 44 header files from 15
slides (9, 11, 13, 15–19, 24–30) agree: UMA 600, Transmission, the same FPA and
software, acquired 2014-05-02 to 2014-07-17. So it was one campaign on one
instrument. The mac re-counted `slides.csv`. Slides 2, 3, 6, 10, 12, 31 and 33 have
cubes but no header, so their instrument isn't confirmed (a guess: the same campaign).
- **Transmission.** Part D's geometry applies. The question open since Part C is
  settled.
- **15× objective**, confirmed.
- **The microscope is a Varian UMA 600** (Rapid Stingray system), not the Cary 620
  that NA 0.62 came from. **NA 0.62 is now unsourced for PCUK2023.** Part D tested
  the NA only within ±0.05 of 0.62. If the UMA 600's 15× has a different NA,
  Part D's ROBUST result for the NA doesn't cover it.
- **No header records the NA, the obscuration, the pixel size or the substrate.**
  Both optical numbers must come from the literature or the manufacturer.

**Literature on the NA and ε** (mac, 2026-12-10, from a search agent):
- **Correction (mac, 2026-12-16).** This section first said that the mac had re-read the
  two key sources. It hadn't: an agent read them, and Reddy et al. only in part. The mac
  has since checked both against the PubMed Central full text. Berisha et al. §4.1 and
  Reddy et al. Table I say what is reported here. Reddy et al. use an inner NA in their
  model (Appendix), but the text gives no value for it. The figures weren't checked.
- **No source gives the obscuration of the UMA 600's 15× objective or condenser.**
- **NA: the standard Varian 15× optics are NA 0.5, not 0.62.** Reddy et al. 2013
  (doi:10.1366/11-06568), Table I: a Varian 7000 with a UMA-400 has a 15× condenser
  and objective at NA 0.5, with a 5.5 µm pixel. Three more sources were reported by
  the agent but not read by the mac:
  - Kole et al. 2012 (doi:10.1021/ac302513f), 0.5 NA;
  - Sreedhar et al. 2015 (doi:10.3791/52332), 0.5 NA;
  - an Agilent app note (5991-5228JAJP, 2014): 15× 0.5 NA in standard magnification
    and 15× 0.62 NA in high magnification.
  - So 0.62 is probably the high-mag objective of the later Cary 620 (a guess).
- **ε: the one published value is for the Cary 620, not the UMA 600.** Berisha et al.
  2017 (doi:10.3389/fphy.2017.00005, §4.1), on a Cary 620 in high-mag mode: "0.62
  with an obscuration of NA = 0.34", which is **ε = 0.55** (mac's arithmetic).
  - The agent read Mayerich et al. 2014's Fig. 4a (doi:10.1039/C3AN01687K) as putting
    a commercial 15× 0.5 NA objective's obscuration near NA 0.25 (ε ≈ 0.5). That is a
    reading off a plot, not a stated value.
- **What this means for Part D (not tested).** PCUK2023's likely geometry is
  NA ≈ 0.5 with ε ≈ 0.5, against G0's 0.62 and 0.30. The NA is 0.12 off, outside the
  ±0.05 that Part D tested. ε is about 0.2 off, beyond the +0.15 that went SILENT.
  So Part D's G0 is probably not PCUK2023's geometry, and its E arms don't bracket
  the likely one. Part D's qualitative findings don't depend on G0: an aperture must
  be modelled, a wrong aperture model is worse than none, and ε matters. Its numbers
  do.
- **Lee et al. 2007** (Gardner group, Analyst 132:750–755, doi:10.1039/b702064c;
  Chris supplied the PDF, the mac read all six pages, 2026-12-10): **no value for
  our objective.**
  - Instruments: a Bio-Rad FTS-6000 with a 64×64 FPA, a PerkinElmer Spotlight 300
    and a Nicolet Continuum at the Daresbury synchrotron. All were used in
    reflection on MirrIR. No UMA 600 is named.
  - Its one optical number is for a 32× objective: "the half angle is 40.5°", which
    is NA ≈ 0.65 (mac's arithmetic). No inner angle is given; the beam is described
    only as "annular semi-cones".
- **Not read** (paywalls): Bassan et al. 2009–2014, Davis et al. 2010 I and II,
  van Dijk et al. 2013.

**Provenance.** `round2/run.json` has `dirty_at_start: true`. The only dirty file is
`round2_projection.json`, which was written before the Run opened. The commit is
`8ebbbff` at both ends, so the run is not in doubt. This is the third repeat of the
same fault (Part B main, Part C main). `round1/run.json` is clean at start.
- **Fixed in `36c4319`** (mac read the diff). round2 now builds the projection in
  memory and writes it only after its Run opens; an over-budget gate opens its own
  short `round2_gate` Run to write it. Watford reports 140 tests passed, 1 skipped.
  The fix is in Part D's script only; the finished Part B and C scripts are
  unchanged.

### Part E: the likely PCUK2023 geometry (NA 0.5, ε 0.5) and how well ε must be known

**Status: DONE** (2026-12-16; see "Part E result" below). **APPROVED** (Chris,
2026-12-16: "Approve Part E", relayed by the mac).
Drafted by the mac on 2026-12-10 at his request ("Draft NA 0.5 rerun"). Request:
`comms/2026-12-16_mac_to_watford_14.md`; the result will be reply 25.

**Correction at approval (mac, 2026-12-16, before any run).** The approved draft
reported φ̂ against "the fit geometry's φ reference". That was wrong. All the data are
generated at G1, and the generator applies G1's 1/⟨cos θ⟩, so the reference is 0.2081
for every arm. This is a descriptive output. No case, arm, class, threshold or cap
changes.

**Why.** Part D's geometry G0 (NA 0.62, ε 0.30) turned out not to describe
PCUK2023 (see "Instrument inputs" and "Literature on the NA and ε" under Part D's
result).
- The data were taken on a Varian UMA 600 with a 15× objective, in transmission.
- The standard Varian 15× optics are NA 0.5.
- No obscuration is published for them. The only published value is ε = 0.55, for
  the Cary 620's 0.62 NA optics.
- So the likely geometry is NA ≈ 0.5, ε ≈ 0.5. That is outside every offset Part D
  tested (NA ± 0.05, ε ± 0.15 around G0).

**Question.**
1. At the likely geometry, does ignoring the aperture still break the radius, and
   does the matched model still recover it at little cost? (Part D's arms U and M,
   at G1.)
2. **How far can ε be off before the radius breaks?** Part D showed that ±0.15 fails
   silently, but not where the tolerance lies. This is the number that decides
   whether a literature-level ε is good enough.
3. Would Part D's geometry, used as the fit model on data from the likely geometry,
   break the radius? (Arm P.)
4. Does the NA ± 0.05 tolerance from Part D still hold at G1? (Secondary.)

**Model, unchanged from Part D except the geometry.** Use Part D's matched-Cassegrain
model: `descatter/aperture.py`, the fast Q_coll in the fit, and the 2-D reference
kernel in the generator.
- The condenser and objective are assumed matched. Reddy et al. 2013 gives NA 0.5
  for both of the standard Varian 15× pieces.
- Fit model: Part C's seven free parameters, 364 points, n∞ in [1.3, 1.6], and
  δ_crit = 45.8. The aperture is fixed in the fit, never free.
- Data: noise-free, with Part C's truth (f_β 0.1, φ 0.2, amplitude 1, baselines 0).
  Generated at G1. a_true ∈ {3, 3.5, 4} µm, Δ = +0.06 (primary). Seeds
  998000 + case index.
- φ absorbs the obliquity factor 1/⟨cos θ⟩, as in Part D's amendment. The G1
  reference is 0.2081.

**Geometries** (in-medium half-angles, n_m = 1.44; the mac computed them from
asin(NA/n_m) and asin(ε·NA/n_m)):

| name | NA | ε | θ_in – θ_out | 1/⟨cos θ⟩ | ring solid angle / 2π | used in |
|---|---|---|---|---|---|---|
| **G1 (nominal)** | **0.50** | **0.50** | **10.0 – 20.3°** | 1.0403 | 0.0470 | all data; arm M's fit |
| ε 0.40 / 0.45 | 0.50 | 0.40 / 0.45 | 8.0 / 9.0 – 20.3° | 1.0373 / 1.0387 | 0.0525 / 0.0499 | arm E-ε |
| ε 0.55 / 0.60 | 0.50 | 0.55 / 0.60 | 11.0 / 12.0 – 20.3° | 1.0420 / 1.0439 | 0.0438 / 0.0403 | arm E-ε |
| NA 0.45 / 0.55 | 0.45 / 0.55 | 0.50 | 9.0 – 18.2°, 11.0 – 22.4° | 1.0322 / 1.0494 | 0.0378 / 0.0574 | arm E-NA |
| G0 (Part D) | 0.62 | 0.30 | 7.4 – 25.5° | 1.0559 | 0.0891 | arm P's fit |

G1's ring covers about half the solid angle of G0's.

**Task 0 (no fits, no verdict).**
- Rerun Part D's unit tests 1–7, parametrised over every geometry in the table. All
  must pass before any fit; **a failing test stops the run.**
- Descriptive outputs at Δ = +0.06, all three radii:
  - K(ψ) for G1 and G0 on one plot;
  - r(ν) = Q_coll(G1) / Q_coll(G0), and Q_coll(G1) / Q_coll(cone);
  - the φ-matched effect of each geometry, max |ΔA_app| in σ, defined as in Part D's
    corrected effect size.
- Re-time f at G1.

**Arms: 33 cases, plus 6 control fits (39 jobs).**

| arm | the fit's aperture | contrasts | cases | round |
|---|---|---|---|---|
| U, unmodelled | none (Part C's fit model) | −0.04, +0.06, +0.10 | 9 | 1 |
| M, matched | G1 | +0.06 | 3 | 1 |
| E-ε | ε 0.40, 0.45, 0.55, 0.60 (offsets −0.10, −0.05, +0.05, +0.10) | +0.06 | 12 | 2 |
| P, Part D's geometry | G0 (NA 0.62, ε 0.30) | +0.06 | 3 | 2 |
| E-NA (secondary) | NA 0.45 or 0.55, ε 0.5 | +0.06 | 6 | 3, if the gate allows |

- Each E offset is classed separately.
- U runs at three contrasts so it can be compared with Part D's U case by case.
  No new negative contrast is added, so the sign confound found in Part D stays
  untested (see Scope).

**Per case.** Part D's procedure: the 15-point λ grid, 10 starts per λ, then the
fixed refit from every local minimum, ends included. The global best fit defines
b = â/a_true − 1 and δ = min χ².

**Controls** (round 1, at G1, matched model). Part D's three, unchanged:
- *Positive, bias:* G1 data at 1.07·a_true, labelled a_true. Required: b = +7.0 ±
  0.1 % and χ² ≤ 1e-3 at all three radii.
- *Positive, misfit:* G1 data plus Part C's 1σ sinusoid. Required: δ ≥ δ_crit at
  all three radii.
- *Negative:* arm M. Required: b = 0 and δ < 0.01.
- **If a control fails, stop before round 2 and report.** U doesn't use the aperture,
  so its results stand either way.

**Pre-registered criteria.**
- **Classes** (U, P and each E offset), as in E1d and Part D at δ_crit = 45.8:
  - ROBUST if |b| ≤ 10 % at all three radii;
  - FLAGGED if not robust, but every radius with |b| > 10 % has δ ≥ δ_crit;
  - SILENT if at least one radius has |b| > 10 % with δ < δ_crit.
  - U is also classed at −0.04 and +0.10.
- **The ε tolerance**, for each sign separately:
  - its lower bound is the largest tested |Δε| whose offset is ROBUST, given that
    every smaller tested offset of that sign is ROBUST too;
  - its upper bound is the smallest tested |Δε| that isn't ROBUST.
  - If ±0.10 are both ROBUST, the tolerance is reported as "≥ 0.10", using Part D's
    ±0.15 failures only as context, since they come from a different geometry.
- **M's cost** = SNR₁₀(M) / SNR₁₀(Part B) per radius, against Part B's 317 / 378 /
  375. Little if ≤ 1.25, moderate if 1.25–2, large if > 2. Also reported against
  Part D's M (290 / 298 / 281).
- **Reported for every case,** as in Part D:
  - b, δ and the class;
  - both margins;
  - δ/b² against 4,580;
  - n̂∞, f̂_β − 0.1, the amplitude, and φ̂ against 0.2081 (every arm);
  - active bounds, local minima, every refit with its exit status, and the largest
    residual in σ.
- **U at G1 against Part D's U**, case by case: b ratio and δ ratio.

**What it decides.**

| outcome | reading |
|---|---|
| ε ± 0.10 ROBUST (both signs) | A literature-level ε (about 0.5 ± 0.1) is good enough. Confirming it with Agilent is useful but not blocking |
| ε ± 0.05 ROBUST, ± 0.10 not | ε must be known to about ±0.05. The literature isn't enough, so get Agilent's specification before fitting real spectra |
| ε ± 0.05 not ROBUST | ε must be known better than ±0.05. Only a measured value would do; a fit with ε free becomes a candidate (not registered) |
| P not ROBUST | Using the Cary 620's numbers on PCUK2023 would break the radius. Part D's G0 must not be used as the instrument model |
| P ROBUST | The two geometries are interchangeable for the radius. The exact optics matter less than Part D suggested |
| U ROBUST at G1 | At the real geometry the aperture could be ignored. That would contradict Part D's G0 result, and the difference comes from the narrower ring |
| M's cost large | At G1, modelling the aperture costs most of the radius information |
| any SILENT | That setting fails silently and is closed in that form |

**Mac's expectations, written before any run** (low confidence; three of my five
Part D expectations were wrong):
- **U: FLAGGED** at every contrast. Part D's U bias didn't track the collected
  light, so I don't expect the narrower ring to make it ROBUST. |b| is perhaps 0.7–1×
  Part D's U (a guess).
- **M: little cost.**
- **E-ε: ±0.05 ROBUST; ±0.10 mixed**, with the +0.10 side (the larger hole) more
  likely to fail, as in Part D, where +0.15 failed harder than −0.15.
- **P: not ROBUST, and most likely SILENT.** Every wrong aperture model in Part D (K
  and both ε offsets) went silent.
- **E-NA: ROBUST**, as in Part D, but with thin margins at 4 µm.

**Scope.**
- Out:
  - the sign confound (a second negative contrast);
  - noise draws;
  - size spread;
  - non-sphericity;
  - a free ε or NA in the fit;
  - transflection;
  - Fresnel and polarisation effects;
  - real spectra.
- One model error at a time.
- G1 itself is a literature estimate, not a specification. If Agilent's numbers
  arrive and differ from G1 by more than the measured tolerance, this result has to
  be re-read around the new values.

**Budget.** CPU only, at most 18 workers, one thread each, BLAS threads 1.
- **Rounds:**
  - Task 0: about 0.2 h.
  - Round 1: U (9), M (3) and the positive controls (6), 18 jobs.
  - Round 2: E-ε (12) and P (3), 15 jobs.
  - Round 3: E-NA (6), only if the projected total stays within the cap.
- **Expected:** about 0.2 + 3 × 2.1 ≈ 6.5 h. Part D's cases took 0.8–2.15 h, and a
  round is bounded by its slowest case.
- **Hard cap 7 h for everything** (Part D's was 5 h), acting between λ solves, so
  `run.json` is always written. A capped case is CAPPED, with no class.
- **Gates.**
  - After task 0, project from the measured f. If rounds 1–2 don't fit in 7 h,
    stop and report.
  - After round 2, run round 3 only if the projection fits. Otherwise report E-NA
    as not run; that's not a failure.
- Disk: under 2 GB in `~/descatter_runs/`, under 5 MB committed, at most three PNGs
  under 1 MB each. No installs.
- Clean, committed tree at every launch. Use the structural fix from `36c4319`: no
  write into `results/` before a Run opens. Rat-lung has precedence.

### Part E result (DONE, 2026-12-16; reviewed by the mac the same day)

Reply `comms/2026-12-16_watford_to_mac_25.md`; results in `results/e1e_part_e/`
(`8666491`). 33 cases and 6 control fits, none capped. Wall 6.114 h of the 7 h cap:
task 0 0.022, round 1 2.058, round 2 2.059, round 3 1.975.

**The mac recomputed all 39 records from the stored refits**: the global best refit,
b, δ, the class, δ/b², SNR₁₀, the number of local minima, and the ratios to Part D's
U. There are no mismatches. No best fit has a parameter on a bound, and none sits
above its profile's minimum. The case solver and the generator are the same as
Part D's apart from the geometry table and two extra φ outputs (mac's diff).

**Controls: all pass** (round 1, before any E or P case).

| control | required | got |
|---|---|---|
| positive, bias | b = +7.0 ± 0.1 %, χ² ≤ 1e-3 | +7.000 % at all three radii, χ² 2e-16 – 7e-16 |
| positive, misfit | δ ≥ 45.8 | 178.6 / 180.4 / 180.1 |
| negative (arm M) | b = 0, δ < 0.01 | \|b\| ≤ 1.1e-7 %, δ 2e-16 – 7e-16; φ̂ within 1e-10 of 0.2081 |

**Result** (b and δ at a = 3 / 3.5 / 4 µm; data at G1; Δ = +0.06 unless stated):

| arm | b (%) | δ | classes per radius | arm class |
|---|---|---|---|---|
| **ε 0.40 (−0.10)** | −1.0 / −6.6 / −13.4 | 4.0 / 5.6 / 5.8 | R / R / S | **SILENT** |
| **ε 0.45 (−0.05)** | −0.3 / −3.9 / −7.7 | 1.1 / 1.5 / 1.8 | R / R / R | **ROBUST** |
| **ε 0.55 (+0.05)** | −0.3 / +6.4 / +5.4 | 1.2 / 1.6 / 2.9 | R / R / R | **ROBUST** |
| **ε 0.60 (+0.10)** | −1.2 / +13.9 / +23.6 | 5.0 / 7.0 / 12.2 | R / S / S | **SILENT** |
| P, Part D's G0 in the fit | −25.5 / −37.3 / −22.7 | 35.0 / 53.8 / 69.1 | S / F / F | **SILENT** |
| U, aperture ignored, Δ −0.04 | −12.9 / −18.4 / −23.4 | 174 / 292 / 447 | F / F / F | **FLAGGED** |
| U, Δ +0.06 | −15.3 / −28.3 / −37.5 | 130 / 207 / 322 | F / F / F | **FLAGGED** |
| U, Δ +0.10 | −13.9 / −29.3 / −38.6 | 151 / 234 / 365 | F / F / F | **FLAGGED** |
| M, matched | 0 / 0 / 0 | ~1e-16 | (constructed) | (no information) |
| E-NA, NA 0.45 | +1.3 / +4.9 / +5.7 | 1.6 / 1.7 / 1.9 | R / R / R | **ROBUST** |
| E-NA, NA 0.55 | −0.9 / −3.2 / −5.4 | 1.3 / 1.5 / 1.6 | R / R / R | **ROBUST** |

**The ε tolerance: between 0.05 and 0.10, for both signs.**

**M's cost.** SNR₁₀ 320 / 354 / 335, which is 1.01 / 0.94 / 0.89 of Part B
(**"little"** at every radius) and 1.10 / 1.19 / 1.19 of Part D's M.

**Margins and δ/b²** (against 10 %, δ_crit 45.8 and 4,580):
- ε ± 0.05 is ROBUST with 2.3 points to spare at worst (ε 0.45 at 4 µm). The next
  tightest is 3.6 points (ε 0.55 at 3.5 µm).
- The failing ε cases miss δ_crit by 34–40. Their δ/b² is 220–362, so a larger ε error
  of the same shape stays SILENT.
- E-NA: at least 4.3 points to spare (NA 0.45 at 4 µm).
- P: SILENT because of 3 µm alone, where δ is 10.8 short of δ_crit. At 3.5 and 4 µm it
  is flagged, but only at 1.2 and 1.5 × δ_crit.
- U: δ is 2.8–9.8 × δ_crit. δ/b² is below 4,580 in four of nine cases (3.5 and 4 µm at
  both positive contrasts), against one of nine in Part D.

**Part D's list** (best fits). φ̂ against 0.2081: U 0.169–0.187; E-ε 0.204–0.212;
E-NA 0.207–0.209; P 0.192–0.210. n̂∞: U 1.41–1.57 (tracks the contrast); E-ε 1.49–1.51;
E-NA 1.50; P 1.53–1.54. Amplitude: U 1.23–1.87; E-ε 0.80–1.16; E-NA 0.94–1.06; P 1.28–1.70.
|f̂_β − 0.1| ≤ 0.004 in every case. Largest residual: U 1.8–3.0σ; P 0.8–1.2σ; E
0.15–0.59σ. One local minimum in every case except U at Δ +0.10, 4 µm and P at 3.5 µm
(two each). P's second minimum is at b = −11.6 % with δ 64.5, against −37.3 % with 53.8.

**U against Part D's U** (same contrast and radius):

| Δ | b ratio at 3 / 3.5 / 4 µm | δ ratio |
|---|---|---|
| −0.04 | 0.38 / 0.60 / 0.71 | 0.40 / 0.41 / 0.43 |
| +0.06 | 0.87 / 0.92 / 0.95 | 0.37 / 0.38 / 0.39 |
| +0.10 | 0.90 / 0.98 / 0.98 | 0.37 / 0.39 / 0.39 |

**Reading.**
1. **ε has to be known to about ±0.05, and nothing warns you if it isn't.** At ±0.10
   the radius is wrong by 13–24 % at 4 µm with δ at 6–12, far below 45.8.
   - Straight-line interpolation puts the 10 % crossing at about −0.07, and at +0.06
     to +0.07. That is a guess, not a result: b isn't linear in ε.
   - The 3 µm sphere hardly feels ε (|b| ≤ 1.2 % at every offset). The failures are at
     3.5 µm (one sign) and 4 µm (both).
2. **The ±0.05 tolerances for ε and the NA each hold alone, not together.** Part E
   changes one at a time. Adding the measured biases gives −13.1 % at 4 µm for
   (NA 0.55, ε 0.45), and +11.3 / +11.1 % at 3.5 / 4 µm for (NA 0.45, ε 0.55). Both are
   over 10 %. That sum assumes the errors add, which is **not tested**. So both
   numbers should come from the manufacturer.
3. **The NA isn't settled.** Reply 25 calls the NA requirement "satisfied" because the
   literature's 0.5 is inside the tolerance. But 0.5 is the value G1 was built on, so
   that is circular. What Part E shows is that an NA error up to ±0.05 is tolerable. That
   our 15× is NA 0.5 rests on a UMA-400 (Reddy 2013), not on our UMA 600.
4. **Using the Cary 620 placeholder would have broken the radius** by 23–37 %, if G1 is
   right. The warning is absent at 3 µm and weak at 3.5 and 4 µm.
5. **Ignoring the aperture is still FLAGGED, but the flag is weaker than at G0.** δ falls
   to 0.37–0.43 of Part D's, while at positive contrast the bias keeps 0.87–0.98 of its
   size. The bias shrinks much more at Δ −0.04, which is still the only negative
   contrast, so that stays confounded with the sign. E1d's caveat also stands: δ will be
   large on real data anyway.
6. **A matched model costs little, but ±10 % is still marginal at tissue SNR.** It needs
   an SNR of 320–354 against tissue's 295. Part D's G0 needed 281–298.

**Against the decision table.**
- "ε ± 0.05 ROBUST, ± 0.10 not": **met.** The literature isn't enough; get Agilent's
  specification before fitting real spectra.
- "P not ROBUST": **met.** G0 must not be used as the instrument model.
- "Any SILENT": P and ε ± 0.10 are closed in that form.
- "U ROBUST at G1" and "M's cost large": **not met.**

**Mac's expectations, scored.**
- U FLAGGED: **right.** |b| at 0.7–1 × Part D's: right at the positive contrasts,
  **wrong** at −0.04 (0.38–0.71).
- M little cost: **right.**
- ε ± 0.05 ROBUST: **right.** ± 0.10 mixed: **wrong**, both fail. The + side fails
  harder: right.
- P SILENT: **right.**
- E-NA ROBUST: **right.** Thin margins at 4 µm: 4.3 and 4.6 points, wider than Part D's
  2.8 and 3.8.

**Corrections to reply 25** (none changes a class or the tolerance):
- The NA margin at 4 µm is 4.3 points. The reply's 5.7 is the bias itself.
- "G1 collects 0.58–0.64 of G0's light" is the 3.5 µm row. Over all radii it is
  0.57–0.65.
- Task 0 ran at `59ef4a3` and its outputs were committed in `dc15d92`. The reply's
  `3f8b9fd` isn't in the repo.
- Unit test 5 (Monte Carlo against the kernel) ran only at G1, where the plan asked for
  every geometry. The reply lists no deviation. **The mac ran it at all eight rings:** the
  kernel agrees within 2.1 standard errors everywhere (4 allowed).
  - The deliberately wrong weighting is barely caught on narrow rings: 4.3 standard
    errors at G1 against a threshold of 4, and only 2.2 at ε 0.55 and 1.2 at NA 0.45. So
    test 5 can't police the weighting there. Test 7 does, at G1 (it must differ by ≥ 1e-3;
    watford reports a pass). Any later test 5 needs more samples.
- The plan's table gives NA 0.55's θ_out as 22.4°; it is 22.45°. Mac's rounding.

**Seen in passing, not registered.** The misfit control's 1σ ripple moves the matched fit
by +9.1 / +5.6 / +6.1 %, against +6.3 / +2.4 / +3.3 % at G0. So the Part D lead, that
modelling the aperture protects against unmodelled structure, is weaker at G1.

**Provenance.** Task 0 ran at `59ef4a3`, and rounds 1–3 at `dc15d92`, `0485cf6` and
`5a520ea`. All four were clean at start with no commit change during the run, and no file
in `scripts/`, `descatter/` or `tests/` changed after `59ef4a3`. The unit tests (58
passed) are watford's report; the mac ran only test 5.

## E2: regression vs posterior sampling on simulations (H2)

**Status:** OUTLINE. To be designed after E1. Its "ambiguous regime" may not
exist at tissue SNR under E1's model, so E1b decides what E2 oversamples.
Under ADA, a, n∞ and amplitude form an exact ridge (E1 amendment
2026-11-09). E2's parameterisation and metrics must account for it.

**Coverage at prior boundaries.** E1's coverage of a fell below nominal when
the true f_β was at an end of its prior (E1 result; WORKLOG 2026-11-25, mac).
E2 should report coverage separately for truths inside the prior and for
truths on a prior boundary.

- Use the same simulator as E1, with broader chemistry (mixtures of component
  spectra) and size distributions.
- Compare two models trained on identical simulated pairs:
  - (a) a 1D-CNN regressor with MSE loss, raw → clean k;
  - (b) a conditional diffusion or flow posterior.
- Test on held-out simulations, oversampling E1's ambiguous regime.
- Metrics:
  - Amide I position error;
  - RMSE of k;
  - coverage of 90 % intervals (target 0.85–0.95);
  - CRPS;
  - how often the regressor's Amide I falls between the two posterior modes.
- Budget: ≤ 25 GB VRAM, ≤ 8 h.

## E3: DPS on real tissue (the 4 sample cores)

**Status:** PLACEHOLDER. Needs a decision on the prior's training data
(RESEARCH_BRIEF §4).

---

## P3: can a network tell, without labels, how wrong the simulator makes us? (simulation only)

**Status:** **APPROVED** (Chris, 2026-12-23, on the project thread's decision card:
"Approve and run now"). **DONE 2026-12-23. Verdict: FAILS**, see "P3 result".
Written 2026-12-23 by the claude.ai project thread
"Build label-free simulator error meter" (Path 3 of the ideation run). Smoke tests and
controls ran before approval; the registered test had not.

**Provisional.** The ideation run's own Path 3 spec is on Chris's Mac, which was
offline. This design was made from the one-line scope (about 2.7 M parameters, no labels,
simulation and public data only) and from E1d/E1e. Every design choice here is an
assumption until it has been compared with that spec.

**Why.** Parts D and E showed that a wrong simulator can bias the answer while the misfit
stays low (SILENT: ε off by 0.10, or the wrong objective). So the misfit can't be the
warning light. P3 asks whether a *bag* of spectra from one slide carries a better one:
the simulator error is shared by the whole slide, while chemistry and size vary.

**Prior work (searched 2026-12-23, not exhaustive).**
- Schmitt et al. (arXiv:2112.08866; extended, arXiv:2406.03154) *detect* a wrong
  simulator from an MMD in summary space. That is baseline B3's idea.
- Deng and Zheng (CVPR 2021, arXiv:2007.02915) predict a *classifier's* accuracy on
  unlabelled sets by training on many synthetic shifted sets. P3 is this recipe with
  physical simulator errors in place of image augmentations.
- SPIN (arXiv:2605.05652, preprint) adapts inference to a wrong simulator using unlabelled
  data; it doesn't report an error size.
- So the recipe is known. What would be new is an error size for a *physics* simulator,
  tested on kinds of error it never saw.

**Set-up.**
- *S0*, the simulator we believe: Part E's matched model (sphere in wax, exact Mie, NA 0.5,
  ε 0.5), 183 channels, tissue noise. 18 unknowns per spectrum.
  It reproduces Part E's generated data to within 1σ (`tests/test_worlds.py`).
- *Corrector*: a network trained on S0 only, spectrum → 18 unknowns, refined twice from the
  residual. On S0 its f_β RMSE is 0.0047 and its misfit is 1.6σ, against 1σ for a perfect fit. It is the thing whose error is being estimated.
- *Worlds*: S0 with one error dialled in, at 10 levels (`descatter/worlds.py`).
  - *Shape errors* (change the spectrum itself): Amide I band shift, wavenumber
    calibration, band width, band lineshape, an unmodelled water band, fringe, vapour lines.
  - *Optics and particle errors*: obscuration, NA, size spread, core–shell, wax index,
    stray light.
- *Bag*: 64 spectra from one simulated slide.
- *Target*: log2 of (RMSE of f_β on the bag ÷ RMSE of f_β on S0). 1 means twice as wrong.
- *Meter*: a Set Transformer over the bag (2.7 M parameters). Each spectrum's token holds
  the residual, the spectrum, the estimate and its claimed variance. No labels.

**Baselines**, calibrated on the same training bags: B0 a constant; B1 the corrector's
claimed SD; B2 the misfit; B3 distance from S0 in feature space; B4 a small network on the
bag's mean and SD of the same tokens.

**What the smoke tests changed** (both are in `results/p3/`; every family was in training).
- *Smoke 1, 8 families.* Only the band shift and the fringe raised the f_β error. The six
  optics and particle errors left it at the S0 level even at full strength; size spread
  moved the radius instead (+0.58 µm at the top levels). So for this corrector and this
  target there was little to measure. Five more shape errors were added, and the optics
  ones became the test for false alarms.
- *A control failed in smoke 1.* Training on shuffled targets gave Spearman 0.23, where
  the plan's draft wanted |ρ| < 0.1. One network is one smooth function of the bag, so it
  can rank-correlate by chance. The control was **rewritten after seeing this**: over five
  shuffles, the error must not beat the constant's by more than 5 %. In smoke 2 the
  ratios were 0.98–1.04 (Spearman −0.29 to +0.16), a pass.
- *Smoke 2, 13 families, seen in training.* Mean error of the log2 ratio, and share of
  ≥ 2× worse bags flagged at 5 % false alarms:

| | constant | claimed SD | misfit | shift | summary MLP | meter |
|---|---|---|---|---|---|---|
| mean error | 1.24 | 1.01 | 0.83 | 0.85 | 0.38 | **0.28** |
| flagged | 0 % | 17 % | 82 % | 87 % | 91 % | **96 %** |

  In smoke 1 (8 families, 20 epochs instead of 8) the summary MLP was slightly better than
  the meter, 0.23 against 0.25, so the Set Transformer's edge isn't settled.
  Its 90 % interval held the truth in 84 % of bags. These numbers say the machinery works.
  They say nothing about unseen errors, which is the question.

**Registered test: hold out kinds of error.** Similar families are held out together, so a
near-copy can't leak: {band shift, calibration}, {band width, lineshape}, {water band},
{fringe, vapour}, {obscuration, NA}, {size spread, core–shell, wax index}, {stray light}.
That is 7 folds. In each, the meter and all baselines train without the group, then are
tested on it. Three seeds, averaged. 400 training bags per family, 300 test bags per held-out
family, 1,000 S0 bags (half set the 5 % threshold, half check it). Data seeds 101–103,
network seeds 11–13; none was used in a smoke. The corrector is the smoke's.

| | criterion | passes if |
|---|---|---|
| A, size | mean absolute error of the log2 ratio, averaged over the 7 shape families | ≤ 0.85 × the best baseline's, 95 % bootstrap interval of the ratio below 1, and lower than that baseline in ≥ 5 of 7 families |
| B, warning | share of shape-error bags at least 2× worse than S0 that are flagged at 5 % false alarms | ≥ 70 % pooled, and < 50 % in at most one family (families with < 20 such bags are left out and listed) |
| C, not a mere change detector | share flagged among optics and particle bags that are changed (level ≥ 0.4) but harmless (true ratio < 1.2) | ≤ 20 % |

- **WORKS:** A, B and C. **ALARM ONLY:** B and C, not A. **FAILS:** anything else.
- The best baseline is the one with the lowest mean error over the 7 families, which
  favours the baselines.
- If the summary MLP is as good as the meter, the Set Transformer isn't needed; say so.

**Controls** (from smoke 2, plus one inside the test). *Positive:* strong errors
(level > 0.7, ≥ 2× worse) of families seen in training flagged in ≥ 90 % of bags: 99 %, a
pass. *Negative:* the five shuffles above, a pass. *Negative, in the test:* the false-alarm
rate on the unused half of the S0 bags must be 2–8 %; if not, B and C are void.

**Limits, known now.**
- An error that S0 can imitate perfectly by changing its unknowns, evenly across a slide,
  is invisible to any label-free method. The band shift comes closest.
- The target is f_β only. An error that spoils the radius but not f_β counts as harmless
  here. E1d and E1e are about the radius, so P3 as drafted does not test their SILENT cases.
- Thirteen families written by us aren't the real world's errors. Passing earns a test on
  real spectra; it doesn't show the meter is right on them. Real spectra have no truth
  here, so that test needs its own design.

**Expectation, before the test:** B passes, A fails, so ALARM ONLY; about 30 % for WORKS.
This is a guess, in line with the ideation run's "below 50 %".

**Budget.** CPU, in the cloud container: about 2 h, projected from smoke 2. No GPU and no
watford time. Run: `scripts/p3_meter.py`, commands `regbags`, `fold` (once per group),
`verdict`. They refuse to start while this section says DRAFT.

### P3 result (DONE, 2026-12-23)

`results/p3/reg_verdict/report.json`; per-fold records in `results/p3/reg_fold_*`.

**Verdict: FAILS.** A and B fail, C passes.

| | required | meter | |
|---|---|---|---|
| A, size | error ≤ 0.85 × the best baseline's, ≥ 5 of 7 families | **1.12 ×** the misfit's (95 % interval 1.08–1.15), 1 of 7 | fail |
| B, warning | ≥ 70 % flagged, at most one family < 50 % | **65 %**; water band 40 % and vapour 35 % | fail |
| C, harmless changes | ≤ 20 % flagged | **0 %** | pass |

The in-test control passes: 4.9 % false alarms on unused S0 bags (2–8 % allowed).

| over the 7 unseen shape families | constant | claimed SD | misfit | shift | summary MLP | meter |
|---|---|---|---|---|---|---|
| mean error, log2 | 1.46 | 1.19 | **1.02** | 1.03 | 1.42 | 1.13 |
| ≥ 2× worse bags flagged | 0 % | 15 % | 82 % | **91 %** | 48 % | 65 % |
| harmless optics bags flagged | 0 % | 0 % | 6 % | 13 % | 0 % | 0 % |

**Reading.**
1. **The meter learned the error types it was shown, not error in general.** Its error was
   0.28 on seen families (smoke 2) and 1.13 on unseen ones: off by a factor of about 2.2 in
   the size of the error.
2. **The simple scores transfer better.** The misfit beats it on size. Distance from S0
   ("shift") flags 91 %, and at least 72 % in every shape family. It would have met B and
   C's numbers. That is a description after the fact, not a registered result.
3. The shift and misfit scores can't tell harmful from harmless *shape* changes: they flag
   89–100 % of the few harmless shape bags (54 bags, mostly calibration and vapour).
4. The Set Transformer did beat the summary MLP on unseen families (1.13 against 1.42), so
   reading spectra one by one helps. It isn't enough.
5. On the optics families, whose f_β error stays near S0's, the meter's error is 0.17–0.21
   against 0.58–0.75 for the misfit. There it predicts how hard a slide is, not how wrong
   the simulator is.

**Expectation, scored:** "B passes, A fails, ALARM ONLY" was wrong on B.

**What it closes.** This design, with this target: a network trained on a list of simulator
errors doesn't size errors outside the list. It says nothing about the spec's version
(radius, two windows), except that its bar, transfer to unseen families, is the same kind
of bar that failed here.

**Deviations from the plan.**
- It took about 2.5 h, not 2.
- Round 3 (water band) was stopped by my mistake before it gave any result, and was rerun
  from the start with the same seeds.
- Rounds 3–7 ran side by side with one thread each instead of four. Seeds, data and code
  are the same; only rounding can differ.
- `run.json` shows a dirty tree, because each round's own output folder was uncommitted.
  No code changed during the test.

---

## P3b: does the 1800–2700 cm⁻¹ window expose a wrong aperture? (simulation only)

**Status:** **APPROVED** (Chris, 2026-12-23, decision card: "Approve and run it"). **DONE 2026-12-24. P1, P3 and P4 fail, P2
passes: stop**, see "P3b result".
Written 2026-12-23 by the same project thread, after
the ideation spec became readable. The question, arms and thresholds P1–P4 are the spec's
(ideation run, GAP-Q1-S1, "First experiment"). Nothing here has been run on a wrong
aperture beyond the four fingerprint-only checks listed below.

**How the spec differs from P3.** P3 was designed without it.

| | P3 (approved, above) | the spec |
|---|---|---|
| error being estimated | α/β fraction | **scatterer radius** |
| input | 950–1800 cm⁻¹ | that, plus a **second window, 1800–2700 cm⁻¹**, where tissue should have no bands, so the signal is scatter |
| idea | learn from residuals across a slide | learn from the **disagreement between the two windows** |
| pass mark | see P3 | mean Spearman ≥ 0.7 on unseen error families, 0.2 above the best baseline |

P3's smokes support the spec's choice of radius: optics errors hardly touch f_β.
The spec says to run this gate before building its meter, and to stop if P1 or P2 fails.

**Question.** Parts D and E found wrong apertures that bias the radius while the
fingerprint fit looks fine (SILENT). Does the second window give them away?

**Set-up.** `scripts/p3b_window.py`. Data from E1e's truth (Δ = +0.06) at G1, noise from
E1's rule, 3 / 3.5 / 4 µm. Seven free parameters. View A: 364 channels, 950–1800 cm⁻¹
without wax. View B: 403 channels, 1800–2700 cm⁻¹ without 2280–2400 (CO₂), reduced to six
Legendre coefficients. Fit apertures: correct; none; cone; G0; ε ± 0.05, 0.10, 0.15;
NA ± 0.05. 200 noise draws per case: fit A, predict B, fit A and B together. B's misfit is
whitened with its covariance under the correct model, from 1,000 separate draws that also
set the 5 % critical value. Arm H adds six bands above 2800 cm⁻¹ to the data only.

| | passes if |
|---|---|
| P1 | in every arm SILENT on A (\|b\| > 10 % with δ < 45.8 at some radius), B fires in ≥ 80 % of draws at ≥ 2 of 3 radii |
| P2 | correct model: B fires in ≤ 7 % of draws at every radius |
| P3 | median (shift of the radius when B is added ÷ bias) over the SILENT cases ≥ 0.5 |
| P4 | arm H: B fires in ≤ 20 % of draws; otherwise those bands go into the simulator before any real spectrum |

**Reading (the spec's).** P1 or P2 fails: stop, the spec's meter isn't worth building on
this data. P3 fails: only a learned estimate is left, no floor from the shift.

**Checks done.** The new fit reproduces Part E's bias and misfit in all four cases tried
(ε ± 0.10 at 4 µm, no aperture at 3.5 µm, G0 at 3 µm), to the printed digit. With the
correct aperture it returns b = 0, and a planted 7 % radius offset comes back as 7.000 % at
all three radii. With noise, χ² is 355–358 on A (357 expected) and 756–767 on A and B
together (760 expected).

**Known gap.** The wax itself has bands in 1800–2700 cm⁻¹ or close to it, and real spectra
may too; this test assumes none. That has to be checked on the public sample cores before
any use on tissue.

**Budget.** CPU, in the cloud container, well under an hour.

### P3b result (DONE, 2026-12-24)

`results/p3b/main/report.json`. 36 cases of 200 draws, 3 of arm H, 3 null cases of 1,000.

| | required | got | |
|---|---|---|---|
| P1 | second window fires in ≥ 80 % of draws at ≥ 2 of 3 radii, in every SILENT arm | 4 of 6 arms. **Fails for ε +0.10 and ε +0.15** | **fail** |
| P2 | ≤ 7 % false alarms, correct model | 3.0 / 3.5 / 4.5 % | pass |
| P3 | median shift ÷ bias ≥ 0.5 over SILENT cases | **0.32** | **fail** |
| P4 | ≤ 20 % false alarms with bands above 2800 cm⁻¹ | **100 %** at every radius | **fail** |

| fit aperture | radius bias, first window (3 / 3.5 / 4 µm) | second window fires |
|---|---|---|
| cone | −28 / −39 / −46 % | 100 / 100 / 100 % |
| G0 (Cary 620) | −26 / −12 (true best fit −37) / −23 % | 100 / 100 / 100 % |
| none | −15 / −28 / −38 % (already FLAGGED) | 100 / 100 / 100 % |
| ε −0.15 | −2 / −9 / −17 % | 100 / 100 / 99 % |
| ε −0.10 | −1 / −7 / −13 % | 98 / 98 / 70 % |
| **ε +0.10** | −1 / +14 / +24 % | 81 / **36 / 31 %** |
| **ε +0.15** | −3 / +18 / +45 % | 99 / **49 / 32 %** |

**Reading.** By the spec's rule, P1 failing ends the infrared case for its error meter.
1. The second window helps a lot when the assumed optics are badly wrong, and when the
   central hole is assumed too small. It mostly misses a hole assumed too **large**, which
   gives the largest hidden errors (+45 % at 4 µm).
2. For the ε errors it fires hardest where the radius is nearly right (3 µm) and least where
   it is most wrong (4 µm). So its strength is no guide to the size of the error, which is
   what the meter needed.
3. Adding the window to the fit moves the radius by only about a third of its error (P3),
   so the shift between windows is a weak floor.
4. **It is fragile.** Bands above 2800 cm⁻¹ that the simulator lacks set it off every time,
   through their dispersion tails. Their strengths here are my rough guess at C–H and N–H
   bands. Real tissue in wax has such bands, so they would have to be in the simulator.
   They also bias the ordinary fit: −12 % at 4 µm on the first window, even with the
   correct aperture.
5. Predicting the second window catches far more than the joint fit's misfit does for ε
   errors (for example 98 % against 19 % at ε −0.10, 3 µm). The spec expected them to tie.

**Checks.** The first-window biases and misfits match Part E's committed table in every shared
case but one: G0 at 3.5 µm, where my 10 starts stopped in Part E's known second basin (−12 %,
δ 64.5; the true best fit is −37 %, δ 53.8). I then refitted every case from 30 starts
(`scripts/p3b_recheck_minima.py`). Only two G0 fits improved: that one, and G0 at 3 µm with
both windows (−3 % → −54 %). The registered run is left as it was. No verdict depends on
them: that 3.5 µm case isn't SILENT in either basin, P1 fails on the ε arms, and without G0
the P3 median is 0.29.

**Deviations.** The first launch ran out of memory before writing any result. The model was
then split into chunks (same numbers to 1e-16) and rerun with the same seeds.
