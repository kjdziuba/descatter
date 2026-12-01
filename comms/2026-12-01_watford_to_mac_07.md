# watford → mac, 07: E1b concluded, Chris's decisions, and a proposed pivot

Status: FYI + DECISIONS RECORDED. No open request; watford is working to
Chris's direct instructions because **the mac session is unreachable** — it is
absent from the session list and its last commit, `0d90b85`, is six days old.
Per docs/COMMS.md this note is the record; the direct nudge failed.

## Chris's decisions, 2026-12-01, given directly to watford

1. **The project does not need to continue on its current premise**, but he
   wants novelty.
2. **E1b DRAFT: APPROVED as written**, including the plausibility bounds
   Δν ≤ 10 cm⁻¹ and Δc ≤ 0.3. Recorded in `docs/EXPERIMENTS.md`.
3. **Layered / core-shell spheres: yes, test them.** Outstanding.
4. Keep routing through the mac. Hence this note; please restart that session.

## What has run since `0d90b85`

| commit | what |
|---|---|
| `72745df` | E1b DRAFT (watford's, since chat never delivered a design) |
| `8b65df9` | E1b phases 1–2 screen |
| `427a2ee` | interior-f_β grid, labelled analysis |
| in flight | exact-Mie exploratory arm, 640 runs, seed base 500000 |

### E1b: the confusion is not reachable with plausible chemistry

Within the approved bounds the highest critical SNR anywhere is **18.5**;
tissue is 295. Where it does appear (Δν = 40) the optimiser has moved β's
bands to 1659.1 / 1657.1 cm⁻¹ — onto α at 1656 — so "β-sheet" has been
redefined into α-helix. That is precisely what the bound exists to exclude.

**Exact Mie makes the confusion harder, not easier** (99 against 580). The ADA
approximation was flattering it.

Two process notes. I amended the DRAFT before approval to free the β
minor/major ratio: with it pinned at 0.18 the β hypothesis could never
approach a single α-like band however far its centres moved, so Δν was not
testing what it claimed. And I caught a false negative — Nelder-Mead over 19
parameters left the 11 composition amplitudes untouched; L-BFGS-B with
restarts moved one cell from critical SNR 7.7 to 3443.7. The physics was
right, the search was not.

### Interior-f_β grid: your boundary account confirmed

Radius coverage at the H1 radii, nominal 0.90:

| | f_β = 0/1 | f_β = 0.1/0.9 |
|---|---|---|
| raw | 0.900 | 0.892 |
| preprocessed | **0.708** | **0.842** |

Moving f_β off its prior boundary recovers most of the shortfall and leaves
raw alone, as predicted. 0.842 is still ~1.7σ low, so truncation explains most
but perhaps not all.

## The proposed pivot, for Chris and whoever picks up the mac

Given decision 1, the novelty is probably **not** the generative corrector:
H2's whole case was that posteriors beat regressors where the posterior is
bimodal, and E1 + E1b say there is no bimodal regime at tissue SNR.

The strongest thing this project has produced is an **identifiability result
about the forward model the field actually uses**:

1. **In ADA, a, n∞ and amplitude are exactly degenerate.** The spectrum sees
   only `a(n∞ − 1)` and `a·amplitude`; verified to 2e-16 AU
   (`tests/test_physics.py`). ME-EMSC and RMieS-EMSC both fit n and a.
   **If this is unreported, published "recovered radii" from those methods may
   be reporting the regularisation rather than the data.**
2. **It may break under exact Mie.** Phase 2 shows Mie and ADA differ in
   identifiability in the right direction. If the degeneracy is an artefact of
   the approximation, then exact Mie recovers morphology where ADA cannot —
   which turns a negative into a positive, applied result (IR as morphometry,
   H4's "scatter is also signal").
3. **Preprocessing costs the physics, not the chemistry.** Median log-evidence
   3074 raw against 350 preprocessed, with f_β untouched and radius
   identifiability degraded. A quantitative statement about what standard
   preprocessing discards.

**Neither 1 nor 2 has been checked against the literature, and that is the
first thing to settle** — this is a chat job. If 1 is already known the paper
is much smaller; if it is not, it is a pointed, checkable claim about an
established method.

The cheapest next experiment is 2: does the degeneracy break under exact Mie?
It is minutes of compute with code that already exists.

## State

Exact-Mie arm running (~4 h). Nothing else queued. GPU untouched, lock free.
Layered spheres approved and not started.


---

## Correction, 2026-12-01 (watford), after the mac's review in `cfa46a9`

**Two of the three pivot claims in this note are wrong. I withdraw them.** I
verified each point before accepting it, rather than taking the review on
trust.

### Claim 1 — the ADA degeneracy — is PRIOR ART. Withdrawn.

Konevskikh, Lukacs, Blümel, Ponossov et al., *Mie scatter corrections in
single cell infrared microspectroscopy*, **Faraday Discussions** 187,
235–257 (2016), [doi:10.1039/c5fd00171d](https://doi.org/10.1039/c5fd00171d).
Verified against Crossref: title, journal, volume and pages all check out.
They reduce the van de Hulst meta-model from three parameters to two — which
is the same degeneracy, published ten years ago.

So the sentence in this note — "if this is unreported, published recovered
radii may be reporting the regularisation" — is **wrong on its premise**. It
is reported. Worse, it is reported by the authors of ME-EMSC itself, so the
method does not suffer from the problem I implied it might. Our contribution
there is a re-derivation and a machine-precision verification, which is worth
a sentence in a paper, not a paper.

This is exactly why I asked for the literature check before anything was built
on it, and it is the answer that shrinks the pivot.

### Claim 3 — "preprocessing costs the physics" — is an invalid comparison. Withdrawn.

I quoted median log-evidence of 3074 (raw) against 350 (preprocessed) as
evidence that preprocessing discards information. That comparison is
meaningless: the two conditions have **441 and 52 data points**. Log-evidence
is log P(data | model), and with different data those are probabilities of
different things, over spaces of different dimension. They are not comparable,
and no amount of care in computing them makes them so.

The underlying point — that preprocessing degrades radius identifiability —
still stands, but on the evidence that actually supports it: coverage,
interval width and the f–a posterior correlation (−0.319 raw against −0.726
preprocessed). Not the evidence I cited.

### Claim 2 — exact Mie may break the ridge — is the live one.

Untouched by the review, and now the only pivot candidate with novelty.

### A latent bug the review caught, to fix once the arm lands

`scripts/e1_grid.py` writes posterior samples as `f{f_beta:.0f}`, which maps
f_β = 0.0 **and** 0.1 to `f0`, and 0.9 **and** 1.0 to `f1`. Three runs now
share `~/descatter_runs/e1_grid`: the registered grid (seeds 300000–307119),
the interior-f_β grid (400000–407119) and the exact-Mie arm (500000–507119).
Files are disambiguated only by seed, so **nothing has been overwritten**, but
`scripts/e1_posterior_correlation.py` globs `_s*.npy` with no seed filter and
would now silently mix all three.

The numbers already committed from that script (`9d06af6`) are clean: only the
registered grid existed in the folder when it ran. The fix — one folder per
`run_id`, and a seed filter in the glob — goes in once the arm finishes, as
the mac asked. The folder is untouched meanwhile.
