# Datasets: what exists, where, and what is special

Access notes: Isilon is the group's network share (Mac: `/Volumes/gardner`
when mounted; lab PC Watford: `/mnt/isilon-gardner`, read-only). Watford has
the GPU. Public datasets can be downloaded anywhere. Nothing here is an input
to this run; these are assets for the ideas.

| Dataset | Modality | Size and structure | Labels | Where | Special |
|---|---|---|---|---|---|
| **PCUK2023 prostate TMA** (public, CC BY 4.0) | FTIR imaging, raw, 949-3800 cm-1 (~1,479 channels), measured **in paraffin**, transmission, Varian UMA 600 15x, 2014 | 1,045 cores, 181 patients, 23 slides, 199 GB | sparse 9-class pixel annotations on 227 cores; aligned H&E | Zenodo 10.5281/zenodo.18671069; source cubes already on Isilon `Group Members/Dougal_Ferguson/Prostate Project/HDF5 Data/` | Patient-level structure, large, public: anything built on it is reproducible by others. Strong slide/batch effect (see 04). |
| PCUK2023 sample (public) | same | 4 cores, raw + preprocessed, 1.7 GB, weights of 10 published classifiers | as above | Zenodo 10.5281/zenodo.17672476; Watford `~/descatter_data/pcuk2023_sample/` | Quick prototyping. |
| **Breast QCL TMA** (used in the tokenisation paper) | QCL imaging, fingerprint, 314 wavenumbers after processing | 174 cores, ~330x330 px per core; ~717 k annotated pixels | 4 tissue classes (cancer epithelium, cancer-associated stroma, normal stroma, normal epithelium) | processed NPZ on Watford; copy on CSF3 scratch (**to verify** current) | Core-level folds exist; rare classes concentrated in few cores. |
| **Prostate QCL + FTIR, matched cores** | both instruments on matched cores | ~1.2 M (QCL) and ~0.57 M (FTIR) 4-class pixels | 4 classes | Watford (processed) | Same tissue, two instruments: a natural cross-sensor pair. |
| **Rat lung** (industry project) | FTIR (8 cm and 4 cm sets) + QCL | ~26 QCL slides; ~120-130 FTIR scans; hundreds of GB | treatment groups; histology (**to verify**) | Isilon `Group Members/Chris/` + LaCie (being consolidated) | Real non-cancer application with an industry partner; multi-instrument. |
| BR20832 breast TMA (public) | FTIR raw + H&E | 181 GB | (see record) | Zenodo record 4986399; processed 10.5281/zenodo.4730312 | Another public FTIR cohort, same group. |
| Simulators (ours) | physics | unlimited | exact ground truth | `DESCATTER:descatter/` (Lorentz oscillators, Kramers-Kronig, ADA and exact Mie, aperture models) | Rare in ML: a differentiable, validated forward model with known failure modes. |
| Lab instruments (new data possible) | Agilent FTIR imaging; Bruker QCL; O-PTIR (mIRage, photothermal, sub-micron, insensitive to scattering); DESI mass spec; ToF-SIMS | n/a | n/a | lab | Same section can be measured several ways (paired, multi-resolution, multi-modal). |
| Other public data (examples, not checked) | Raman/IR spectral libraries, other groups' IR tissue datasets, hyperspectral remote-sensing benchmarks | | | | "Or even more" is allowed: name the dataset and check it exists. |

Known data facts with consequences:
- PCUK2023 raw files: the `/mask` in `*_raw.h5` has the wrong shape; use the
  one from `<core>.h5`. "Preprocessed" there is most likely a 2nd derivative of
  vector-normalised spectra with wax and CO2 bands cut.
- Paraffin (wax) bands dominate parts of the PCUK2023 spectra (up to 4.8 AU).
