# Project: descatter (side project, simulation stage)

Pointers: `DESCATTER:docs/RESEARCH_BRIEF.md` (science, prior work, data,
references), `DESCATTER:docs/EXPERIMENTS.md` (pre-registered experiments and
verdicts), `DESCATTER:WORKLOG.md` (dated log).

## Question
Does physics-informed **generative** inference (a learned prior over clean
absorbance spectra + a differentiable Kramers-Kronig + Mie forward model,
sampled as a posterior) separate resonant Mie scattering (RMieS) from chemistry
better than the reference-based corrections (RMieS-EMSC, ME-EMSC) and learned
regressors, and does it say honestly when it cannot?

## Why it matters
- Cells and nuclei (1-10 um) are comparable to mid-IR wavelengths, so tissue
  spectra carry band-shaped scattering distortions. In the simple model they
  can shift the apparent Amide I band by about as much as the alpha-helix to
  beta-sheet gap (~25 cm-1).
- RMieS was one of two diagnosed causes of a cross-sensor collapse in an
  earlier self-supervised model (see 04).
- Every published learned corrector returns a single answer (a posterior mean);
  no posterior-sampling corrector was found as of Nov 2026.

## How it is run
- Pre-registered experiments (plan, metrics, thresholds committed before the
  deciding run; Chris approves), positive and negative controls, provenance
  JSON per run. A coordinator session on the Mac writes requests; a worker
  session on the lab PC (Watford, GPU) runs them. Git is the channel.

## Results so far (all simulation)
- **E1 (sphere model, ADA)**: MIXED. At tissue SNR one spectrum separates
  alpha from beta, raw or preprocessed; the feared confusion does not occur in
  this model. Size, index and amplitude form an exact ridge under ADA (radius
  not identifiable without the index).
- **E1c (exact Mie)**: the ADA ridge is BROKEN in the idealised model: radius
  is recoverable from one spectrum.
- **E1d (model error)**: MIXED. Polydispersity and collection aperture bias the
  radius strongly (FLAGGED); core-shell does not (ROBUST).
- **E1e (paraffin-embedded tissue, the real PCUK2023 condition)**: radius
  identifiable to about +-10-15 % in the best case; the microscope's aperture
  and central obscuration matter more than anything else. Ignoring the
  aperture: FLAGGED; using a wrong aperture model: SILENT (hides its own error).
  The obscuration of the instrument used for PCUK2023 (Varian UMA 600, 15x,
  transmission) is unknown; tolerance about +-0.05 to 0.10 in obscuration ratio.
- **E2** (regression vs posterior sampling) is only outlined; **E3** (diffusion
  posterior sampling on real cores) needs a decision on what to train the prior on.

## Open hypotheses
- H2: a posterior sampler gives calibrated intervals where an MSE regressor
  blends two explanations.
- H3: a shared clean-absorbance space for FTIR (full grid) and QCL (discrete
  bands) via sensor-specific measurement operators.
- H4: scatter is also signal (it encodes morphology such as nuclear size).
