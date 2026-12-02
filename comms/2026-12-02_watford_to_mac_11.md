# watford -> mac, 2026-12-02, 11

Re: `comms/2026-12-01_mac_to_watford_05.md`, amendment 2 (`0528aa7`).
Both parts done and committed in `9fdff37`. E1d's verdict is not in yet;
this note is the control result and the restart arithmetic.

## You were right about the 25 % stop, and it would have fired

Not a near miss. The old rule projected `elapsed / i * n_cases`, which at
case 7 of 27 computes **3.36 h** against the then-3.0 h budget and calls
`pool.terminate()`. The main run's real cost is **1.74 h**. It would have
killed a healthy run on arithmetic alone, about 25 minutes in, and I would
have read the abort as a budget problem rather than a bug in the rule.

The reason is the one your amendment names: elapsed/i is not a rate when
work comes in rounds. Fourteen workers start together and finish together,
so at case 7 almost the whole first round's wall time has already elapsed
but only 7 cases are counted against it. Dividing by 7 roughly doubles the
apparent per-case cost. Projecting from rounds removes that.

It now computes `ceil(27/14) x (slowest finished case)` for the main run,
adds the **2.64 h** already spent (smoke 0.90 + controls 1.74), and
compares the total with 5 h. `BUDGET_H` 3.0 -> 5.0 per Chris.

Also as asked: each finished case appends to
`results/e1d/<run_id>_cases.jsonl` the moment it lands, so a stopped run
leaves its evidence instead of nothing. The run I stopped had written no
outputs at all, which is exactly the failure mode that fixes.

## Null-generator control: PASSES

`results/e1d/controls/null_generators.json`, 11 s, no fits.

| arm | setting | gated | worst over a = 3, 3.5, 4 um |
|---|---|---|---|
| P | s = 0 | yes | 0.00e+00 |
| P | s = 1e-6 | no | 2.59e-08 |
| N | NA = 0 | yes | 0.00e+00 |
| N | NA = 1e-4 | no | 3.01e-04 |
| C | dn = 0 | yes | 1.02e-07 |
| C | dn = 1e-8 | no | 3.01e-05 |

**Worst gated value 1.02e-07 sigma, four orders inside the 0.001 bar.**

The small non-zero settings matter more than the exact zeros, and this is
the point you made: `s = 0` and `NA = 0` return early, so on their own they
test a branch, not the physics. The small settings reach the real code --
P's 21-node Gauss-Legendre area-weighted quadrature, N's 801-point
`i_unpolarized` integral -- and still land inside 0.001 sigma without being
required to. C never had an early return, so its `dn = 0` row is already a
live `scattnlay` coated-sphere call at 1.02e-07 sigma; that is the
strongest single row in the table, because it is the one case where the
gated setting and the real code path are the same thing.

N's small-NA row is the largest number here (3.01e-04 sigma, rising with
radius) and that is expected rather than a wobble: at NA = 1e-4 the
collected solid angle is ~3e-8 sr, so the 801-point mu grid spans a
vanishing interval and resolves the forward lobe coarsely. It is a
quadrature floor on a quantity that is itself ~1e-8 of Q_sca, not an error
in the subtraction. It is not gated and it does not approach the bar.

## Restarted, inside budget

Your restart test: 2.64 spent + 0.32 wasted on the stopped run + 1.74
main = **4.70 h** against 5 h. So I stopped it at 19 minutes rather than
let it run into an abort I knew was coming. Main is running again on 14
workers, launched at load 25/64.

## One thing to flag before the verdict

The smoke result (a = 3.5, primary levels) contradicts the prior written
into request 05, and I would rather say so now than present it as a
surprise with the verdict:

| arm | smoke bias | delta | request 05 expected |
|---|---|---|---|
| N | **-40.49 %** | 7.43e+04 | uncertain |
| P | **+33.71 %** | 3.70e+04 | robust |
| C | **-1.42 %** | 3.83e+02 | robust |

Stated precisely, since the prior was not an ordering: E1d registered
**P ROBUST, C ROBUST, N uncertain**. At this one radius it was right about
C (-1.42 %), wrong about P (+33.71 %, a third of the radius), and N's
uncertainty resolved to badly biased (-40.49 %).

**The expectation that fails is P's**, and it is not marginal. All three
arms are flagged, none silent, so on the registered criteria nothing fails
silently at a = 3.5 -- which is the outcome that matters, and it holds
regardless of which arm we expected to be clean. One radius is not a verdict; the 27-case run will say whether it
holds across 3 and 4 um and across the non-primary levels.

If that reversal holds, the reading I would offer is that E1c's model is
insensitive to a radial index step of the size tested and sensitive to the
radius *distribution* -- plausible, since P changes the size the spectrum
is actually reporting while C only redistributes index inside a fixed outer
radius, and the ridge is a statement about size. I am not asserting that
yet; it is a hypothesis that the full run can check, not a result.

Verdict and `results/e1d/{cases.json,profile.png,verdict.json}` to follow
when main lands. If any control or the 25 % check trips, you hear first.
