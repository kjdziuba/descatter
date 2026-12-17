# Other work and evidence (shorter pointers)

## Rat-lung project (industry partner Syngenta)
- FTIR and QCL imaging of rat lung sections; the comparison involves
  bleomycin-treated vs saline animals (a lung-fibrosis model) (**to verify**:
  labels, histology scoring, animal counts, timepoints).
- Data: Isilon `Group Members/Chris/` and a LaCie drive being copied to Isilon
  (Dec 2026): QCL ~26 slides; FTIR "8cm" set (~120-130 scans) and a "4cm" set.
- Code lives in a separate repo (`rat-lung-project`), not in this kit.

## Spectral-JEPA (self-supervised, cross-sensor)
- A joint-embedding predictive model trained across sensors collapsed across
  sensors: macro-F1 0.044 across sensors vs 0.566 within a sensor.
- Two diagnosed causes: RMieS (scatter) and disjoint per-sensor manifolds.
- Code on the lab PC (`~/Projects/jepa`), not in this kit (**to verify** status).

## Spectral explorer findings (Dec 2026, on the public PCUK2023 sample, 4 cores)
- The slide of origin is guessable from spectra 90 % of the time (69 % after
  cutting wax bands, 82 % after a scatter correction): strong batch/slide signal.
- Class F1 on an unseen slide ~0.55-0.58 whatever the preprocessing; an
  autoencoder representation never transferred to an unseen slide.
- Across 108 preprocessing pipelines the best F1 was 0.62 vs 0.37 for
  slid (shifted) labels.
- 58 % of the strongest scatter-term pixels sit on corpora amylacea (5.5 % of
  tissue), so reference-based correction treats their chemistry as scatter.
- Caveat: four cores only. Treat as hints, not results.

## Lab infrastructure work (Dec 2026)
- A dataset README standard and a lab data register are being rolled out;
  this improves what data in the lab is findable (useful for any "use all the
  lab's data" idea).
