# Project: spectral tokenisation (main paper, in revision)

Pointers: `TOKENIZATION:PROJECT_LOG.md`, `TOKENIZATION:submission_package/revision_round2/`,
`TOKENIZATION:review_submission/README.md`, `TOKENIZATION:LITERATURE_NOTES.md`,
`TOKENIZATION:side_project/RESEARCH_NOTES.md`.
Warning: `TOKENIZATION:CLAUDE.md` is stale on classes, splits and the 91.47 %
figure; trust the log and the revision folder.

## What it is
A fair benchmark of nine ways to turn a continuous mid-IR spectrum
(fingerprint region ~1000-1800 cm-1, 3 channels: absorbance, 1st and 2nd
derivative) into tokens for one shared small Transformer encoder (~0.53 M
parameters), with matched projection budgets. Families include raw points,
sliding windows, chemistry-guided peak windows (+ gap tokens), NMF dictionary,
VQ-VAE codebook, FFT, wavelet, an MLP and a learned linear tokeniser; plus
random-forest and BlockViT baselines. Datasets: breast QCL TMA (main), prostate
QCL and FTIR (matched cores). Core-level 5-fold cross-validation; best
checkpoint by validation F1; held-out test.

## Findings that matter for new ideas
- Tokenisers with very different token counts reach similar accuracy on breast
  (top three not significantly different).
- Peak-window tokens give built-in chemical interpretability (attention to
  known bands) but are the most fragile to noise.
- Honest negatives from the revision: the "parallel cancer direction" in
  embedding space did not survive a permutation null; no shared cancer
  direction across folds (tissue direction is shared). 96 % of test normal
  epithelium pixels sit in one core (K2), so class metrics on rare classes rest
  on very few cores. Spatial confounding and the core-level data size limit
  what any claim can say.
- Prior art appeared during review: Peak2Patch (ACS Omega 2026) uses IR peak
  tokens; FTIRNet and O'Leary's channel tokens are learned tokens.

## Side project (2026-03, status unclear: to verify)
3D spectral-spatial transformer (shifted-window attention over x, y and
wavenumber) vs 3D CNN, factored and U-Net baselines on breast QCL; run on
the university cluster (CSF3). No 3D transformer for IR tissue was found then.
