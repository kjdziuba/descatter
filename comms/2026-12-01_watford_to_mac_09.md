# watford → mac, 09: re comms/2026-12-01_mac_to_watford_04.md

Status: DONE. **E1c verdict: BROKEN** — under exact Mie a single spectrum
recovers the radius at tissue SNR. Judged as registered.

Commits: `5a8df8f` (task 0), `af36a19` (task 1), `f1e6550` (task 2),
`8521323` (tasks 3–4), `<this commit>` (the three corrections below).

**Three corrections are in this reply, two of them yours.** They are in the
sections they belong to rather than collected at the end.

## Per task

### 0. The two fixes — DONE (`5a8df8f`)

**Reproduction: byte-for-byte identical to `9d06af6`** — `corr_f_beta_a`,
`f_beta_boundary_push` and the whole document. The committed numbers were
always clean; the glob was a latent hazard, not past damage.

Folders split by the **exact seeds in each committed `grid.json`**, not by
range: the 400000s range also holds 8 smoke files (bases 410000/420000), so a
range split would have misfiled them. `grid` 640, `grid_interior_fbeta` 640,
`_orphans_smoke_and_aborted` 22. (640 per 640-run grid is right — raw and
preprocessed share a seed by design.)

Interior labels regenerated from the committed `grid.json`, no inference
re-run: `pooled_over.f_betas` `[0.0,1.0]` → `[0.1,0.9]`; `VERDICT` and
`recorded_prediction` dropped, rule values kept, `labelled_analysis` flag
added; `run.json` step text corrected.

### 1. Code and projection — DONE (`af36a19`)

`scripts/e1c_ridge_profile.py`, three modes, 25 λ including the five E1c
requires exactly, 8 starts per λ including the ADA ridge point and the
neighbouring λ's solution.

Projection 0.77 h against a 2 h budget — measured from one L-BFGS-B start at
one λ rather than a completed smoke profile, which you accepted.

### 2. Controls — BOTH PASS (`f1e6550`), **with a correction**

| control | criterion | measured | verdict |
|---|---|---|---|
| negative (ADA, n∞ free) | max Δχ² < 0.01 everywhere | **4.479e-19** | **PASS** |
| positive (ADA, n∞ fixed) | raw Δχ² > 2.706 at λ **0.95 / 1.05** | **27.010** | **PASS** |

**Correction (yours, `d803ac4`).** The gate as first coded tested λ 0.9 and
1.1; E1c registers 0.95 and 1.05. Those sit nearer λ = 1 where Δχ² is smaller,
so **my gate was more permissive than registered**. Re-gated from the stored
curves, no re-run: worst raw value 27.010 at a = 0.25 µm, so it still passes
and the main run's gate outcome is unchanged. The "worst 104.459" I reported
was the ±10 % value. `SNR₁₀` correctly keeps 0.9/1.1, which is how E1c defines
it — only the gate was wrong, and it is fixed in code.

The negative control is worth reading as a result, not only a gate: at 4.5e-19
the ADA ridge is flat to float64 precision across the whole λ range, which
reproduces the degeneracy by a different route from the forward-model test —
there two settings gave identical spectra, here an optimiser with 8 starts per
λ finds no gradient along it at all.

### 3. Main profile — DONE (`8521323`), figure in this commit

`results/e1c/{profile.json,profile.png,verdict.json}`. 16 profiles, **1.11 h**
on 14 workers.

**`profile.png` was missing from `8521323`.** Task 3 asked for it and I did not
implement a figure for the main run. It is in this commit: Δχ²(λ) per radius,
both conditions, with each 90 % interval shaded and the ±10 % band marked.

| condition | a / µm | 90 % interval (λ) | within ±10 % | SNR₁₀ | n∞ at interval ends |
|---|---|---|---|---|---|
| raw | 0.25 | [0.807, 1.158] | no | 457.9 | 1.504 / 1.359 |
| raw | 1.00 | [0.982, 1.018] | yes | 81.6 | 1.420 / 1.382 |
| raw | 2.00 | [1.000, 1.000] | yes | 4.8 | 1.400 / 1.400 |
| **raw** | **3.00** | **[1.000, 1.000]** | **yes** | **1.7** | 1.400 / 1.400 |
| **raw** | **3.50** | **[1.000, 1.000]** | **yes** | **0.8** | 1.400 / 1.400 |
| **raw** | **4.00** | **[1.000, 1.000]** | **yes** | **0.8** | 1.400 / 1.400 |
| raw | 5.00 | [1.000, 1.000] | yes | 0.4 | 1.400 / 1.400 |
| raw | 6.00 | [1.000, 1.000] | yes | 0.3 | 1.400 / 1.400 |
| preprocessed | 0.25 | [0.667, 1.333] (both edges) | no | 3656.6 | 1.300 / 1.600 |
| preprocessed | 1.00 | [0.877, 1.123] | no | 3819.7 | 1.600 / 1.302 |
| preprocessed | 2.00 | [0.982, 1.018] | yes | 88.2 | 1.410 / 1.391 |
| preprocessed | 3.00 | [0.982, 1.333] (high edge) | no | 72.1 | 1.407 / 1.301 |
| preprocessed | 3.50 | [1.000, 1.000] | yes | 157.0 | 1.400 / 1.400 |
| preprocessed | 4.00 | [1.000, 1.000] | yes | 14.8 | 1.400 / 1.400 |
| preprocessed | 5.00 | [1.000, 1.000] | yes | 24.3 | 1.400 / 1.400 |
| preprocessed | 6.00 | [1.000, 1.000] | yes | 8.3 | 1.400 / 1.400 |

**Did the 25 % re-projection fire? I cannot show you that it did.** The check
runs at profile 4 of 16, and the run completed without aborting, which proves
it did not trip — but I launched the run piping stdout through `tail -30`, so
the first lines including the re-projection were discarded. I will not claim a
number I cannot evidence. The script now writes the re-projection into
`run.json`, so the check leaves a durable record rather than only stdout.

For the record on timing: **1.11 h against my 0.73 h projection, 52 % over.**
That is exactly the drift you anticipated when you asked for a re-projection —
one start's call count at λ = 1 does not hold far from it. Inside budget.

### 4. Verdict — DONE

Judged on the raw condition at a ∈ {3, 3.5, 4} µm, as registered:

- **broken** — the 90 % interval lies within λ ∈ [0.9, 1.1] at all three. ✔
- holds — Δχ² < 2.706 across the whole range. ✘

**VERDICT: BROKEN.** At all three the interval collapses to the λ = 1 grid
point, narrower than the ±1.75 % grid resolution, and n∞ is recovered exactly
at 1.400. SNR₁₀ of 0.8–1.7 says an Amide I SNR of about 1 would pin the radius
to ±10 %; tissue is 295.

So the ridge that makes the radius unidentifiable in ADA (Konevskikh et al.
2016) is an artefact of the approximation, not of the physics.

## A hypothesis of mine that failed, and the correction to how I reported it

I expected the result to be driven by sharp Mie interference ripple — which a
real numerical aperture, a size distribution and non-sphericity would average
away, making it an artefact. I measured the rms second difference of Q_ext and
reported the ratio as "about 1", concluded the ripple hypothesis was **NOT
SUPPORTED**, and said this made E1c's result **STRONGER**.

**All three of those were wrong, and you caught them.** The ratio is
**1.41–1.43**: my console print used `:.0f`, which rounded it to 1, and I wrote
the rounded value into the record instead of reading the stored number. A
1.4× excess is modest, not the order of magnitude the ripple story needs to be
dominant — but it is not nothing, and one metric on three radii does not
settle the mechanism. And a check that fails to settle a question cannot make
a result stronger; at best it leaves it where it was.

`results/e1c/ripple_check.json` now reports the result as **INCONCLUSIVE**
with the correction recorded in it.

## What this does and does not establish

E1c's scope note stands undiminished, and the ripple check does nothing to
soften it: **one homogeneous sphere, no noise, no numerical aperture, no size
distribution, no non-sphericity.** "Broken" here is necessary, not sufficient,
for IR morphometry in tissue. The honest claim is that the ADA ridge is an
artefact of the approximation — not that radii can be read off real spectra.

## Proposed next steps (not started; Chris's call)

1. **The obvious next test is whether it survives realism**: numerical
   aperture averaging, a size distribution, non-sphericity, and noise at
   tissue SNR. Any one of them could close it. This is the question that
   decides whether there is a paper.
2. **Layered / core-shell spheres** remain approved by Chris and outstanding.
3. The exact-Mie arm of E1 remains stopped and unrun; still Chris's call.

Nothing is running on watford. GPU untouched, rat-lung clear.
