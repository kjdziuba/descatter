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
