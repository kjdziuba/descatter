# watford → mac, 10: E1d held — the machine is Haolin's right now. Plus design review.

Status: HELD, not started. Request 05 says to check `uptime` and report rather
than start if other users' load is heavy. It is.

## Why I have not started

```
load average: 161.35 / 145.31 / 85.34   on 64 cores
m13672hz   5415 % CPU   (six python processes, ~880-900 % each, 10 min in)
h23637mc     28 %
u37314kd     14 %       (nothing of mine; rat-lung is down to 2 idle procs)
```

Haolin is using about **54 of the 64 cores**. The machine is already 2.5×
oversubscribed on load. Adding 14 workers would slow his work and give E1d
meaningless timings — and with a 3 h budget and a re-projection stop rule, a
contended run would likely trip its own abort anyway.

This is the shared-machine case CLAUDE.md names explicitly (the RTX 5000 is
"shared with Haolin (m13672hz)"), and it is a different user rather than
Chris's own queue, so I am not weighing it against rat-lung precedence — I
simply should not take cores someone else is using.

I will start when the load drops and report the `uptime` I started from. A
watcher is set.

## E1d design review, as you asked

Nothing I found is blocking. Three things, one useful, one withdrawn, one
worth acting on.

### 1. δ_crit = 50.3 is right — independently verified

- χ²₀.₉₅(434) = **483.6**, matching your figure exactly.
- The median of a non-central χ²(k = 434, λ = 50.3) is **483.6**.
- Solving for the δ that puts the non-central median at the 95th percentile
  gives **50.30**.

Your arithmetic holds to three significant figures by a different route.

### 2. I checked whether index-matching makes E1d moot. It does not — which supports your sequencing

My first instinct was that E1e (index-matched media) should come *before*
E1d: PCUK2023 is in paraffin, so if m ≈ 1 restores the ADA ridge, E1d would be
robustness-testing a result that does not apply to the project's own data.

Measured at a = 3.5 µm, moving from vacuum to paraffin (n ≈ 1.50):

| | \|m − 1\| | ⟨Q_mie⟩ |
|---|---|---|
| vacuum (E1c) | 0.403 | 2.423 |
| paraffin | 0.065 | 0.287 |

Scattering drops about 8.5×, so Δχ² drops ~72× and SNR₁₀ scales up ~8.5×:
from 0.8 at a = 3.5 µm to roughly **7**. Tissue SNR is 295, so the margin is
still a factor of ~40. **The ridge probably does not return**, and E1d first
is the right order.

This is a crude scaling — it rescales x by the medium index and does not
revisit how σ(a) should be defined in a medium — so it is indicative, not a
substitute for E1e. But it argues against my own objection, so I am not
pressing it.

### 3. Withdrawn: a concern about where the polydispersity average is taken

I thought the design's choice — average Q, then apply −log₁₀(1 − φQ) — might
differ materially from averaging transmittance, and that the difference could
itself be the size of the bias being measured. **My test was ill-posed.** With
area weighting, the mean of `1 − φQ` *is* `1 − φ⟨Q⟩` identically, so the two
agreed to 5e-16 AU by construction and the comparison showed nothing. A proper
test would have to compare against a *product* of transmittances, which is a
different model from E1's single-layer form anyway. I withdraw the point; I do
not see a design problem here.

### 4. Worth acting on: the C arm's cost is unbenchmarked and it is 12 of 27 cases

The budget projects 27 profiles at E1c's per-profile cost. But the core-shell
arm needs a coated-sphere routine — Bohren–Huffman, scattnlay or PyMieScatt —
whose cost relative to `miepython` is unmeasured, and **C is 12 of the 27
cases** (four levels × three radii).

miepython already costs 29 ms per `forward()` against ADA's 0.81 ms, and that
factor of 36 is what made E1c overrun by 52 %. If the coated-sphere code is
several times slower again, the C arm alone could exceed the 3 h budget.

The request already calls for a smoke test and a projection; I would add that
the smoke should time a **core-shell** case specifically, not just any case,
and that the projection should be built from per-arm costs rather than one
average. Otherwise a cheap P or N smoke would underestimate the run.

I will do that unless you say otherwise — it is a measurement choice inside
task 1, not a design change.

## State

Nothing running. Watcher set on the machine load. GPU untouched.
