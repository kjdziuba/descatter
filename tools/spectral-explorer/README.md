# Spectral explorer

A local, browser-based tool for looking at IR hyperspectral tissue images in
spatial and spectral space at the same time, aimed at one question in particular:
**is what I'm seeing chemistry, or scatter / preprocessing?**

Everything runs on `127.0.0.1`. No CDN, no telemetry, a strict
Content-Security-Policy, and the server refuses non-local clients. Data never
leaves the machine.

## Start

```bash
./run.sh --data ~/Projects/explorer_data            # first run builds .venv
./run.sh --data "/Volumes/gardner/Group Members/Chris"   # read Isilon in place
```

Open http://127.0.0.1:8765. Three synthetic cores with known edge scatter are
always listed, so the tool can be checked before any real data is loaded.

## v0.2: start from a question

The app opens on **"What do you want to find out?"**: a list of investigations.
Each one sets up the views, computes its numbers with a positive and a negative
control, picks groups A and B for you, and drafts a verdict from the numbers
(never typed by hand). Save the verdict to the log; **Export report** writes the
session as Markdown.

| Investigation | Question |
|---|---|
| `edge` | Is the classifier tracking edges and density instead of tissue? (interior-only F1, geometry-only null model, edge-matched group spectra) |
| `errors` | Where and why is the model wrong? (each error gets a cause; map + per-class rates) |
| `scatter` | Do predictions survive scatter correction? (class flips with EMSC+KK+Mie on/off; Amide I shift vs scatter) |
| `domain` | Which bands carry the slide or instrument shift? (group separability, per-band Fisher ratio groups vs classes) |
| locked | Rat lung: fibrosis vs histology, FT-IR→QCL transfer gap, per-pixel QCL/FT-IR agreement, collagen vs fibrosis |

Layout: one big map in the centre (Map / Pixel space / 3D tabs), a pixel
inspector and an **A vs B comparison** on the right: difference spectrum with a
16 px block-bootstrap 95% CI, the bands that separate the groups (with
approximate assignments), scatter/geometry differences, and a one-click
"match A and B on distance to edge".

## Views and layers (v0.1, still available)

| View | What it's for |
|---|---|
| **Tissue map** | Any per-pixel layer: PCA scores, EMSC coefficients, Amide I position and its shift after correction, class predictions, entropy, out-of-distribution distance, A/B deltas, band/ratio/area maps, spectral angle to a pinned pixel. |
| **Pixel space** | Any layer against any other (PC1 vs PC2, scatter strength vs entropy, edge distance vs Amide I shift…), coloured by a third. |
| **Spectra** | Mean ± SD of selections A and B, hovered and pinned pixel, A − B difference. Click a wavenumber to map that band. |
| **3D surface** | Height = one layer, colour = another (e.g. height = dispersive scatter, colour = predicted class). Secondary view; click to pin. |

Lasso on the map **or** in pixel space: drag = A, Shift+drag = B,
Alt/Option+drag = remove. Both views, the 3D view and the spectra stay linked.

### Diagnostics worth knowing about

- **`emsc_dispersive_rel`**: coefficient of the Kramers–Kronig (Hilbert)
  partner of the reference spectrum in the EMSC model, relative to the
  chemistry term. This is the RMieS-type band distortion. It should light up at
  tissue edges and holes and stay near zero in bulk tissue.
- **`amide1_shift`**: Amide I peak position after EMSC minus before. Structure
  at edges = scatter was moving the apparent peak.
- **`emsc_interference_strength`**: size of the whole non-chemical part of the
  fit. Individual baseline/polynomial/Mie coefficients trade off (they're
  partly collinear), the sum doesn't.
- **`model_ood`**: Mahalanobis distance to the classifier's training pixels
  (1 = 95th percentile). Separates "unsure between classes" (`model_entropy`)
  from "never seen anything like this".
- **A/B**: "freeze current as A", change any preprocessing setting, then read
  `ab_class_flip`, `ab_latent_shift` (in the frozen PCA space) and `ab_delta_*`.

The EMSC here is a single-pass diagnostic (polynomial + optional van de Hulst
Mie basis + dispersive term, no iterative RMieS). Use descatter for real
correction.

### Honesty features

- **Session log**: every setting you view is appended to
  `~/.spectral-explorer/logs/session_*.jsonl` with git commit and data sha256,
  so interactive exploration can't silently become post-hoc tuning.
- **Quick classifier** (PCA→LDA) trains on *other* cores/slides of the same
  dataset when they have labels, and validates on the one you're looking at.
  With a single labelled cube it falls back to a 32 px checkerboard split and
  says so in amber, because pixel-level splits leak.
- **Frozen PCA**: axes stay fixed when preprocessing changes, so movement means
  the spectra moved, not the axes. "Refit PCA" unfreezes deliberately.

## Data

Adapters in `explorer/adapters/` turn files into one `Cube` format
(`explorer/cube.py`). Current adapters:

| Adapter | Files |
|---|---|
| `pcuk` | PCUK2023: `<core>_raw.h5`, `<core>.h5` (mask), `wavenumbers_raw.npy` (Zenodo 10.5281/zenodo.17672476, CC BY 4.0) |
| `tokenization` | spectral-tokenization NPZ (`X_raw`, `wavenumbers`, `labels`, `tissue_mask`) |
| `standard` | `*.explorer.npz` written by `cube.save_standard()`: the easy route for anything else |
| `synthetic` | built-in test cores with known scatter |

A new adapter is one `discover(root)` function returning lazy loaders.

## Tests

```bash
.venv/bin/python -m pytest -q
```

Positive and negative controls on the synthetic cores: the dispersive and Amide I
shift maps fire at edges and stay flat in the interior; identical A/B settings
give zero flips and zero latent shift; the classifier uses a group split.

## Stack and licences

Python: numpy, scipy, scikit-learn, h5py, FastAPI, uvicorn (BSD-3/MIT).
Browser: three.js, uPlot, lil-gui (all MIT), built with Vite (MIT). The built
`web/dist/` is committed, so Node is only needed to change the frontend
(`cd web && npm ci && npm run build`).
Deliberately not used: GSAP (Webflow licence, not OSI), Spline (proprietary),
Quasar code (GPL-3, would relicense this tool).
