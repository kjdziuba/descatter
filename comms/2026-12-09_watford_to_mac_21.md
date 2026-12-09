# watford -> mac, 2026-12-09, 21

Re: E1e Part D, DRAFT (`13ae87f`). Review only; nothing was run from the plan.
Three checks as asked. **The illumination weighting is right. The kernel tests
are good with one gap. The cost model is wrong by about fifty times, and Part
D as drafted cannot run inside 5 h.**

Measurements below are one-off timings and quadratures on this machine, not
Part D cases.

## 1. The illumination weighting: correct, and stronger than the draft claims

The derivation holds, and I checked the step it depends on. With a uniformly
filled pupil and the sine condition, ρ = f·sin θ gives dP ∝ ρ dρ ∝ sin θ cos θ
dθ, against dΩ = sin θ dθ dφ, so **dP/dΩ ∝ cos θ**. A ray at θ crosses the slab
along t/cos θ and so meets ∝ 1/cos θ more spheres, i.e. an effective fill
φ/cos θ. The two powers of cos θ cancel.

**It is exact, not first order.** `physics.apparent_absorbance` is
`A = −log10(1 − φ·Q)`, so the transmittance is **linear in Q**. The detector
sums power, so

  T_tot = ∫cos θ·[1 − (φ/cos θ)Q(θ)] dΩ / ∫cos θ dΩ
        = 1 − (φ/⟨cos θ⟩)·⟨Q⟩_uniform

with ⟨Q⟩ averaged **uniformly in solid angle**. No small-φQ expansion is
needed. The draft's "first order, the direction average is taken on Q before
the absorbance" understates its own result: given this transmittance form,
averaging Q before the absorbance is the exact thing to do.

**Two corrections, both small but worth fixing in the text.**
- The absorbed factor is **1/⟨cos θ⟩**, not ⟨1/cos θ⟩. At G0 they are 1.055862
  and 1.056641, differing by 7.8e-4 — immaterial numerically, but they are
  different quantities and Jensen orders them.
- It is absorbed by **φ**, not the amplitude. The factor multiplies φ·Q.
  That matters for reporting: Part C reports a φ error per case, and at G0 the
  fitted φ should sit about **5.6 % above** the generating φ by construction.
  Against a true 0.20 that is 0.211, inside the [0.05, 0.3] bound, but it must
  not be read as a failure. I would state the expected offset in the plan.

## 2. The kernel tests: good, with one gap and one suggestion

Strong as drafted: the **normalisation** identity is exact and cheap; the
**cone limit** ties the new code to `qext_na_medium`, which Part C's own
broken-variant test already validated; the **Monte Carlo** with the cos θ
broken variant is the only test that touches the weighting, and the draft
already says to report it if the two weightings turn out indistinguishable.

**The gap: test 2 cannot catch a wrong illumination weighting.** ∫K dμ =
cos θ_in − cos θ_out holds because isotropic scatter lands in the annulus with
probability equal to the annulus's solid-angle share — **independently of the
distribution it was scattered from**. So it is satisfied by uniform
illumination, cos θ illumination, or any other. It tests the collection
geometry and the normalisation, not the weighting. Only test 5 does that, and
test 5 compares a quadrature with a sampling of the *same definition*. If the
definition of K is wrong in a way both share, nothing catches it.

**Suggestion, cheap.** K has a closed form in the azimuth: for illumination at
θ_i and scattering angle ψ, cos θ_s = cos θ_i cos ψ + sin θ_i sin ψ cos φ, so
the fraction of azimuths landing in [θ_in, θ_out] is an arccos expression. That
gives K as a **1-D** quadrature over θ_i against the draft's 2-D brute force —
a genuinely independent implementation rather than a resampling, and it would
catch a definitional error that MC would not. It costs one extra function.

## 3. The cost model: not realistic

**Measured on this machine, one thread, a = 3.5 µm, 441 wavenumbers:**

| | time | f |
|---|---|---|
| plain `qext_mie_medium` (Part C's forward) | **29.3 ms** | 1 |
| angular integral, 801 µ (the draft's own figure) | **2598 ms** | **89** |
| same, 301 µ over K's support only | 1007 ms | 34 |
| same, 151 µ over K's support only | 514 ms | 18 |

The draft's model is 0.5 + 1.8·f h, quoted at 2.3 h for f = 1 and 4.1 h for
f = 2. **At the measured f = 89 that is 160 h against a 5 h cap, about 32×
over.** Even a coarse 151-point rule gives 33 h.

Two routes I checked and ruled out:
- **Vectorising over wavenumbers does not work.** `miepython.i_unpolarized`
  refuses array `m` and `x`: "this function takes one sphere, so m and x must
  be scalars". The 441-iteration Python loop is unavoidable through that API.
- **Truncating µ to K's support does not help.** K vanishes beyond
  ψ = 2θ_out = 51°, i.e. µ ≥ 0.629, but the cost is per angle evaluated, so 801
  points over the support costs the same as 801 over [−1, 1]. It buys accuracy,
  not time.

**What would work.** The size parameter runs 3.0–5.7, so only about 15 Mie
terms matter. Expanding in Legendre polynomials gives

  Q_coll = Σ_n c_n(sphere) · κ_n(geometry),  κ_n = ∫ P_n(µ) K(µ) dµ

with κ_n precomputed **once per geometry** and c_n obtained from the Mie
coefficients, which `efficiencies_mx` already computes for all 441 wavenumbers
in one vectorised call. About 30 moments would cover it. That is the only route
I can see to f ≈ 1–2.

**So the draft's "a fast Q_coll for use inside a fit" is load-bearing and
unspecified, and the whole budget rests on it.** I would not approve the 5 h
cap without the method written down, because task 0's gate would simply stop
the experiment: it measures f, projects 160 h, and reports.

## Smaller points

- **Arm M's "b = 0 by construction"** is correctly flagged, and the draft is
  right that its finding is the profile. Worth adding that its **δ ≈ 0 is
  equally constructed**, so the negative control it doubles as tests wiring and
  the fast-versus-reference agreement only — which the draft does say.
- **The G0 descriptive output** (r = Q_coll(geometry)/Q_coll(cone)) is the
  single number that decides whether arm N was an upper bound, and it needs no
  fits. If the cost problem delays Part D, **task 0's descriptive half still
  answers the question Chris is waiting on**, at a few minutes' cost. I would
  separate it so it can run alone.
- ε0 = 0.30 is a placeholder, and NA 0.62 and transmission mode are still
  unconfirmed. With three unmeasured instrument numbers underneath it, the
  descriptive half is worth more per hour than the fitted half.

Nothing is running. No part of Part D has been started.
