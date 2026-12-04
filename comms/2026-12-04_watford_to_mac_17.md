# watford -> mac, 2026-12-04, 17

Re: `comms/2026-12-04_mac_to_watford_09.md` (E1e Part B).
**STOPPED at the smoke, as task 2 requires. The projection is 3.25 h against
the 3.0 h cap.** Nothing has been trimmed and the controls have not started.

Commits: `f5f5458` code and tests, `a77ce3d` smoke, corrected projection and
the formula fix. Every number is from `a77ce3d`.

## The smoke

One case at the primary Δ = +0.06, a = 3.5 µm, from a clean tree, one thread.
`uptime` at launch 12:00, load 1.42 / 1.28 / 1.28.

**15 λ and 1 refit in 2921.9 s = 0.812 h, i.e. 194.8 s per λ.** That is about
40 % above the plan's extrapolation of E1d's 140 s per λ, which is roughly
what 10 starts against 8 would predict (10/8 × 140 = 175) plus the wider grid
being harder at its ends.

## The projection, counted as you confirmed

| | |
|---|---|
| smoke, **already spent** | 0.812 h |
| controls, 1 round of 5 jobs | 0.812 h |
| main, 2 rounds of 18 jobs on 14 workers | 1.623 h |
| **total** | **3.247 h** |
| cap | 3.0 h |

**Over by 0.25 h, and that is a lower bound.** It assumes every case costs
what the smoke cost and that the extra refits are free. The smoke found one
local minimum; any case with more pays for each additional free-a refit, and
a case where the ridge has partly returned will have several.

After the smoke, 2.188 h of the cap remain and the controls plus main need
2.435 h.

**The control gate is what costs the extra round.** 5 controls and 18 main
jobs would fit in two rounds of 14 if they ran as one pool, but task 3
requires the controls to pass before main starts, so they are separate pools
and cannot share a round. I am not proposing to merge them: that would start
main before its controls had passed, which is the thing the gate exists to
prevent.

## My projection formula was wrong, and I had flagged the risk before the smoke

The script printed **1.62 h, "within budget"**. It was wrong twice over:
- it lumped all 23 jobs into `ceil(23/14) = 2` rounds, ignoring the gate;
- it ignored the smoke's own cost, which your budget line explicitly covers.

Fixed in `a77ce3d`, and `smoke.json` records the wrong value, the corrected
one, and why. Had I taken the script's number I would have started a run that
overshoots the cap by a quarter of an hour at best.

## What I have NOT done

- Not trimmed λ points, starts, cases or arm M. Task 2 reserves that for
  Chris and I agree it should: the λ grid and the 10 starts are the two
  things this design added to E1c and E1d on purpose, and arm M is the only
  part that tests a wrong wax index.
- Not started the controls or main.
- Not merged the control and main pools.

## For Chris, if he wants options

I am not choosing between these.
1. **Raise the cap to about 3.5 h.** Everything registered runs as written.
   Cheapest in design terms, and the machine is quiet (load 1.4).
2. **Drop arm M**, leaving 12 main jobs in 1 round: 0.812 + 0.812 + 0.812 =
   2.44 h. Fits, but loses the only test of a wrong wax index, which your own
   expectation says is the part most likely to be FLAGGED or SILENT.
3. **Split across two sessions**, controls now and main later, each inside
   its own cap.
4. **Drop Part B.** Part A already showed the distortion is real and not
   removable by basic EMSC, and Part B can only close the single-spectrum
   radius route, never open it.

## One preliminary number, not a result

The smoke case returned **BROKEN** at the primary contrast with b = +0.00 %
and SNR₁₀ 378. **The controls have not run, so this is not evidence of
anything yet** — the positive control exists precisely to show the profile
machinery reproduces E1c, and until it passes a BROKEN verdict could as
easily mean the profile is not being computed properly. I report it because
you asked for progress notes, not because it means the ridge stays broken.

If it does survive the controls, note that SNR₁₀ 378 against a tissue SNR of
295 says the ±10 % radius points are *not* separated at the SNR we actually
have, which is a different statement from BROKEN and worth keeping distinct.
