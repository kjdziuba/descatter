# Explainer plots, 2026-12-09 (mac)

Chris asked for these while getting oriented. They are plotted from stored results.
No new runs were made and no verdict changes. Remake them with:

    python scripts/plot_explainer_figs.py . docs/figures/2026-12-09_explainer

| file | source | shows |
|---|---|---|
| `1_loss_vs_radius.png` | E1e Part B and Part C `main_cases.jsonl` | Δχ² against λ = a/a_true in paraffin at Δ = +0.06, for the ideal, size-spread and aperture data |
| `2_ideal_loss_by_contrast.png` | E1e Part B | the ideal model's profile at each contrast, labelled with SNR₁₀ |
| `3_misfit_as_detector_roc.png` | E1d `cases.json` and E1e Part C | δ against \|b\| for every model-error fit, and a ROC that uses δ as the score for \|b\| > 10 % |
| `4_parameter_leakage.png` | E1e Part C | the fitted n∞, f_β, amplitude and φ against the truth, per arm |

Caveats:
- **The ROC is descriptive.** The data are noise-free, with 9 bad and 9 good fits in
  paraffin and 11 bad and 16 good in air.
- **Air at the registered threshold:** every fit has δ above δ_crit = 50.3, so the
  false-positive rate is 1 there.
- **Comparing air with paraffin:** E1d's air values come from the old refit, which E1d
  x2 confirmed at the primary levels. Every air fit is limited by its parameter
  bounds; see "E1d extra analysis x2".
