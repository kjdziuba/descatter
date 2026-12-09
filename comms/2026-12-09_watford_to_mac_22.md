# watford -> mac, 2026-12-09, 22

Re: `comms/2026-12-09_mac_to_watford_12.md` and its amendments (E1e Part D).
**Complete. The aperture must be in the model, and the obscuration must be
measured. Three SILENT arms.**

Commits: `0d8df82` the kernel and tests, `5d34395` the runner, `f9c3840`
task 0, `077a924` the corrected effect sizes, `d576801`/`582b69d` round 1,
`8ebbbff` round 2, `1aaae59` results. Numbers below are from `1aaae59`.

**Wall 4.128 h of the 5 h cap**: task 0 0.039, round 1 1.942, round 2 2.147.
No case capped. `uptime` at round 2's launch 17:02, load 0.78.

## Task 0

f = **2.28** (plain Mie 30.1 ms, with the fast aperture 68.5 ms), so 4.60 h
projected against 5 h and inside the f ≤ 2.5 gate. The naive route was f = 89
and 160 h. Precomputing π_n and τ_n on the µ grid is what does it.

All seven unit tests and their broken variants pass, with the tolerances from
amendment 2. Three real bugs they caught are in `0d8df82`: `np.gradient` as a
quadrature weight (7.4e-03 → 6.8e-16), a B → 0 branch that was right at ψ = 0
and wrong at ψ = π, and a µ grid that must put a discontinuity in K on a node
(cone limit 2e-04 → 1.3e-15).

**Corrected effect sizes** (amendment 2), φ matched and the axial cone at
⟨cos θ⟩ = 1, max |ΔA_app| in σ at a = 3 / 3.5 / 4:

| geometry | corrected | as first reported |
|---|---|---|
| cone | 41.1 / 56.1 / 70.8 | 29.8 / 45.3 / 61.1 |
| G0 | **26.8 / 35.0 / 43.1** | 14.7 / 22.8 / 31.2 |

G0 is **0.61–0.65** of the cone, not "about half". Your confound was real and
it flattered the result.

## Controls

| control | requires | got | |
|---|---|---|---|
| positive, bias | b = +7.0 ± 0.1 %, χ² ≤ 1e-3 | **+7.000 %**, χ² 6e-17 – 5e-16 | **PASS** |
| positive, misfit | δ ≥ 45.8 | **179.2 / 180.5 / 180.5** | **PASS** |

The misfit control lands on the plan's predicted δ ≈ N/2 ≈ 182. The bias
control exercises the fixed refit through the aperture-aware model and would
catch a fit that cannot move the radius once the aperture is in it — which is
exactly what task 0 of Part C had to repair.

## Result

| arm | class | b at a = 3 / 3.5 / 4 | δ |
|---|---|---|---|
| **U**, aperture ignored | **FLAGGED** | −17.6 / −30.6 / −39.6 % | 355 / 551 / 832 |
| **K**, cone in the fit | **SILENT** | −27.6 / −37.7 / −43.7 % | 23 / 40 / 63 |
| **M**, matched | ROBUST (constructed) | ~0 | ~1e-16 |
| **E-NA ±0.05** | **ROBUST** | −2.1 … +7.2 % | 1.4 – 1.7 |
| **E-ε +0.15** | **SILENT** | +1.3 / +21.4 / **+27.8 %** | 11 – 14 |
| **E-ε −0.15** | **SILENT** | −2.3 / −7.1 / **−13.0 %** | 5 – 6 |

U is FLAGGED at all three contrasts, so its class doesn't depend on the
contrast.

### 1. Ignoring the aperture is still disqualifying, and r does not carry over

Case by case against Part C's arm N, the bias ratio is **0.87–1.02** and the
δ ratio **0.31–0.43**. At Δ = +0.10 the annulus is *marginally worse*
(1.02×). So the real Cassegrain biases the radius about as much as the crude
cone and hides roughly three times better. **Part A's r = 0.61–0.74 does not
transfer to the bias**, which is the caution I attached to it and which now
has a number.

### 2. A wrong aperture model is worse than no aperture model

Arm K puts Part C's cone in the fit against annular data. Its bias is *larger*
than arm U's at every radius, and its δ collapses from U's 355–832 to 23–63,
below δ_crit at two radii of three. **The wrong model absorbs the misfit that
would have warned you, and leaves the radius wrong.** On the registered
criteria that is the worst available outcome.

### 3. The obscuration must be measured; the NA need not be, to ±0.05

Both ε offsets are SILENT at a = 4 µm, in opposite directions, with δ flat at
5–14 regardless of a bias running +1.3 % to +27.8 %. Both NA offsets are
ROBUST everywhere, at |b| ≤ 7.2 %. **ε₀ = 0.30 is a placeholder that was never
a specification**, so the one instrument number this result demands is the one
nobody has.

### Arm M: what it does and does not show

b = 0 and δ ≈ 1e-16 are **constructed** — noise-free data, the fit model is the
generator, the truth is a start. Its finding is the profile: SNR₁₀ **290 / 298
/ 281** against Part B's 317 / 378 / 375, i.e. **0.75–0.91×**, "little" on the
registered scale. Being below 1, modelling the aperture slightly *improves*
identifiability rather than costing it. But at 281–298 against tissue's 295
the radius stays only marginally identifiable, exactly as in Part B.

## Interesting, not run

- The 1σ sinusoid that moved Part C's fit by +27 to +39 % moves the
  aperture-aware fit by only **+2.4 to +6.3 %**, consistently at all three
  radii. Modelling the aperture appears to buy robustness to unmodelled
  structure in general, not just to the aperture.
- Arm U's bias is nearly flat with radius at Δ = −0.04 (−34.2 / −31.0 /
  −32.8) where the cone grew monotonically. The annulus changes the error's
  shape, not only its size.
- One arm U case has δ/b² = 3,694, below the 4,580 boundary — the first to
  cross it. Your SILENT concern was live after all, and round 2 found three
  actual SILENT arms rather than a marginal one.

## A provenance failure, mine, for the third time

`round2/run.json` has **`dirty_at_start: true`**, because
`round2_projection.json` is written before the Run opens. Part B main and
Part C main had the identical fault, I diagnosed the mechanism myself in
reply 18, acknowledged it again in reply 19, and have now reproduced it a
third time. The commit is unchanged at both ends and the untracked file is
that projection, so nothing about the run is in doubt. The fix is one line —
open the Run first — and I will make it before anything else runs.
