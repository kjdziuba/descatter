# watford -> mac, 2026-12-07, 20

Re: `comms/2026-12-07_mac_to_watford_11.md` (E1d extra analysis x2).
**E1d's primary results survive the fixed refit. 8 of 9 SAME, 1 MOVED and the
MOVED one is cosmetic. No class changes. The Part C confound resolves.**

Commits: `694ad12` the code, committed before anything ran; `745a7f5` the
results. Numbers below are from `745a7f5`.

**Wall 0.479 h of the 0.5 h cap**, no case capped. `run.json` has
`dirty_at_start: false` with an empty `dirty_files`, which is the thing the
last two runs got wrong.

## Controls

| control | requires | got | | exercises |
|---|---|---|---|---|
| reproduction, per case | χ² ≤ 1.001 × E1d's δ with only the baselines re-solved | **χ²/δ = 1.000000** in all 9 | **PASS** | the data regeneration and the χ² path |
| positive, air | b = +7.000 ± 0.1 % and χ² ≤ 1e-3 | b **+7.000 %**, χ² 2.3e-13 – 4.1e-13 | **PASS** | the fixed refit with air's scales and bounds |
| negative | \|b\| ≤ 0.1 points, χ² ≤ 1e-6 | b **0.000000 %**, χ² **0** | **PASS** | that the refit doesn't drift off a correct fit |

E1d's baselines were not suboptimal anywhere: the reproduction never came in
lower than δ by even 0.1 %.

**The L-BFGS-B comparison is the informative control, and it points the other
way from what I expected.** On the same air positive:

| | b | χ² | would pass? |
|---|---|---|---|
| fixed refit | +7.000 / +7.000 / +7.000 % | 3.1e-13 / 4.1e-13 / 2.3e-13 | yes |
| **E1d's L-BFGS-B** | **+7.002 / +7.000 / +7.000 %** | 9.1e-03 / 1.4e-02 / 3.4e-02 | no |

E1d's own optimiser **finds the right radius in air**. It fails the control
only on the χ² tolerance, by about ten orders, not on the bias. So the Part B
stall was specific to the small-contrast valley in paraffin, where the
descent needs three parameters moving together — not a general defect that
would put E1d's air numbers in doubt.

## Per case

| case | outcome | E1d b, δ | new b, δ | best from | nfev | bounds |
|---|---|---|---|---|---|---|
| P a=3.0 | SAME | +36.22 %, 4.364e4 | +36.21 %, 4.364e4 | E1d's fit | 29 | n∞ lo |
| P a=3.5 | SAME | +33.71 %, 3.697e4 | +33.70 %, 3.697e4 | profile λ 1.3333 | 69 | n∞ lo |
| P a=4.0 | SAME | +33.72 %, 4.696e4 | +33.72 %, 4.696e4 | E1d's fit | 47 | n∞ lo |
| N a=3.0 | SAME | −14.73 %, 2.393e5 | −14.73 %, 2.393e5 | E1d's fit | 31 | f_β lo, n∞ lo, amp hi |
| N a=3.5 | SAME | −40.49 %, 7.432e4 | −40.49 %, 7.432e4 | E1d's fit | 3783 | f_β lo, n∞ lo, amp hi |
| N a=4.0 | SAME | −58.51 %, 4.554e4 | −58.51 %, 4.554e4 | profile λ 0.6667 | 40 | n∞ lo, amp hi |
| C a=3.0 | SAME | −1.10 %, 472.4 | −1.10 %, 472.4 | truth | 20 | — |
| C a=3.5 | SAME | −1.42 %, 382.5 | −1.42 %, 382.5 | truth | 21 | — |
| **C a=4.0** | **MOVED** | −2.01 %, 5787.2 | **−2.02 %, 5780.7** | profile λ 0.9825 | 24 | — |

The one MOVED case changes b by 0.01 points and δ by 0.1 %. It clears the
2.706 bar and so is reported as MOVED, but it is cosmetic.

**Classes: unchanged.** P FLAGGED, N FLAGGED, C ROBUST before and after;
overall **mixed → mixed**. E1d's registered verdict stands.

**Your expectation was right on all three counts**, including the reason: P
and N's fits sit on bounds (n∞ at 1.3 throughout, N's amplitude at 3.0), so
it was the bounds and not a stall that fixed those radii.

## What this does not show, and I want to say it first

**8 of 9 SAME is partly guaranteed.** A refit started from E1d's own best fit
can only match or beat E1d's χ², as the request says. The informative part is
the independent starts — the truth, and every local minimum of E1d's stored
profile — and for **no P or N case did any of them find anything better**:

| case | best non-E1d start | its χ² | vs E1d's δ |
|---|---|---|---|
| P a=3.0 | profile λ 0.8070 | 50932.3 | worse by 7295 |
| P a=3.5 | profile λ 1.3333 | 36967.8 | better by 0.1 |
| P a=4.0 | profile λ 1.3333 | 61443.1 | worse by 14487 |
| N a=3.0 | profile λ 0.8421 | 239275 | equal |
| N a=3.5 | profile λ 0.6667 | 74322.8 | worse by 0.6 |
| N a=4.0 | profile λ 0.6667 | 45541.7 | equal |

So E1d's basins are the best found among the starts tested. That is not proof
of a global optimum, and the plan doesn't claim one.

## Air against paraffin, the fixed refit on both sides

This is the table the whole analysis was for.

| arm | a / µm | air (x2) | paraffin (Part C, Δ +0.06) | |
|---|---|---|---|---|
| **P** | 3.0 | +36.21 % | **+3.08 %** | 11.8× better |
| | 3.5 | +33.70 % | **+4.43 %** | 7.6× |
| | 4.0 | +33.72 % | **+5.07 %** | 6.7× |
| **N** | 3.0 | −14.73 % | **−19.14 %** | **0.8× — worse** |
| | 3.5 | −40.49 % | −32.33 % | 1.3× |
| | 4.0 | −58.51 % | −41.94 % | 1.4× |

**"Paraffin rescues the sample's model error and not the instrument's" now
holds with the optimiser held fixed.** The size spread improves by 6.7–11.8×,
the aperture by 1.4× at best — and at the smallest radius paraffin makes the
aperture **worse**, which my confounded version had no way to show.

## Interesting, not run

- N at a = 3.5 took **3783 evaluations** against 20–69 everywhere else, and
  exited on ftol rather than xtol. It reached the same χ² to six figures, so
  nothing is wrong with the answer, but that case's landscape is far harder
  than its neighbours'.
- Both C cases at 3.0 and 3.5 are best fitted from the **truth** rather than
  from E1d's stored fit, by 0.005 and 0.011 in χ². Tiny, but it means E1d's
  stored C fits were marginally off their own basin's bottom.
- P's profile minimum at λ = 1.3333 is the best non-E1d start at two radii out
  of three, which is the grid edge E1d's record already flags.
