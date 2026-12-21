# ESTIMATE: usage, time, and a cheaper variant

## The honest part first

Anthropic does not publish the 5-hour window or the weekly limit as a number
of tokens; plans are described as multiples of Pro usage, and Fable 5.2 draws
the allowance faster than Opus 5.5 (on Max it may use at most half of the
weekly limit). So this estimate is built in two layers:

1. **Tokens and API-equivalent cost per stage** (computed from a stated model
   of each agent; reasonably solid, +-50 %).
2. **Fraction of a 5-hour window** (a conversion I cannot verify; a guess).

The run then **calibrates itself**: Chris reads the usage meter before Stage 1
and after the first two Stage 1 agents, and the orchestrator re-projects.
Treat the window figures below as a starting guess until that reading exists.

Prices used (per million tokens, input / output; cache reads):
Opus 5.5 $4 / $20, Fable 5.2 $8 / $40, cache reads ~$0.20 (third-party
summaries of Anthropic's pricing, Dec 2026). Cache writes counted at 1.25x input.

## Agent model (per agent)

Context per agent: ~20 k tokens at start (system prompt + kit text ~4 k +
template). Each tool call adds ~3 k tokens of results. Every turn re-reads the
context (mostly from cache). Thinking at effort max/xhigh ~2-3 k tokens per
turn; at high ~1 k.

## Quality variant (default)

| Stage | Agents x model/effort | Tool calls each | Tokens processed (cache reads) | Output tokens | API-equivalent | Wall time |
|---|---|---|---|---|---|---|
| 0 context check | 1 x Opus high | 25 | ~1.2 M | ~25 k | ~$1.5 | 10 min |
| 1 round 1 | 10 x Fable max | 45 | ~4 M each | ~140 k each | ~$84 | 2 x 45 min (5 parallel) |
| 2 cross-talk | 10 x Fable xhigh | 15 | ~0.9 M each | ~33 k each | ~$25 | 20 min |
| 2 moderators | 2 x Fable max | 10 | ~0.6 M each | ~40 k each | ~$6 | 15 min |
| 3 prior-art hunters | 6 x Opus max | 50 | ~5 M each | ~125 k each | ~$29 | 40 min |
| 3 reality checks | 3 x Opus max | 30 | ~2.5 M each | ~70 k each | ~$9 | 25 min |
| 4 synthesis | 1 x Fable max | 20 | ~2 M | ~60 k | ~$4 | 30 min |
| 4 red-team | 1 x Opus max | 30 | ~2.5 M | ~60 k | ~$3 | 20 min |
| explainer | 4 x Opus high | 5 | ~0.3 M each | ~10 k each | ~$2 | 4 x 4 min |
| orchestrator | Opus high | ~80 turns | ~5 M | ~50 k | ~$3 | (whole run) |
| **Total** | 38 agents | | **~95 M** | **~2.5 M** | **~$165 (range ~$110-250)** | **~4 h of machine time** + your reading at gates |

Where it goes: about half the usage is Stage 1 (ten agents thinking at max
effort while searching). Output and thinking tokens dominate the cost, not
the reading.

### As a share of a 5-hour window (guess, to be calibrated)

My working assumption, from public reports of heavy Claude Code use on Max
plans (not an official figure): one 5-hour window is roughly $35-60 of
API-equivalent usage on **Max 5x** and $140-240 on **Max 20x**, and Fable
usage counts about twice as fast as Opus because it is priced twice as high.

| Plan | Quality variant | Planned sessions |
|---|---|---|
| Max 20x | about **1-1.5 windows** of usage | 3-4 sittings anyway, because of the three gates |
| Max 5x | about **3-5 windows** | spread over 2-3 days |
| Pro | not practical (Fable only as paid usage credits) | use the economy variant |

It also uses part of the **weekly** limit: on Max 20x perhaps 15-25 % of a
week (guess), more on Max 5x. If you have other heavy work that week
(rat-lung, the paper revision), schedule around it.

### Suggested window plan (quality, Max 5x; Max 20x merges rows)

| Window | Work | Gate |
|---|---|---|
| 1 | Stage 0, answer questions; Stage 1 Q1 (5 agents) | G1 inside |
| 2 | Stage 1 Q2 (5 agents); Stage 2 cross-talk Q1 | |
| 3 | Stage 2 cross-talk Q2 + moderators | G2 |
| 4 | Stage 3 checks | G3 |
| 5 | Stage 4 synthesis + red-team | end |

A window running out mid-stage costs nothing but time: finished agents keep
their files and are not re-run.

## Economy variant (`VARIANT = economy`)

Same design (still 5 + 5, still cross-talk inside groups, still independent
checks), with these cuts:
- Opus 5.5 instead of Fable 5.2 everywhere (effort high for agents, xhigh for
  moderators, max for synthesis);
- round 1 tool budget 25 instead of 45;
- 3 prior-art hunters and 2 reality checks instead of 6 and 3;
- no red-team of the synthesis.

| | Quality | Economy |
|---|---|---|
| API-equivalent | ~$165 | **~$50** (range ~$35-75) |
| Max 20x windows | ~1-1.5 | **~0.3-0.4** |
| Max 5x windows | ~3-5 | **~1-1.5** |
| Machine time | ~4 h | ~2.5 h |
| What you lose | | weaker first-round ideas (less search, weaker model), fewer novelty checks: the most likely loss is an idea that is quietly already published |

Recommendation: given your preference for quality over cost, run **quality**.
If you want a cheaper sanity check first, run economy once; ideas that come up
in both runs are the strongest signal you can get.

## Stage 3b gap round (added Dec 21, calibrated on the first run)

First-run calibration: one 5-hour window holds about 5 Fable-5.2-max agents.
Gap round with 4 gaps = 4 Fable-max designers + 4 Opus-max re-checks + 1
explainer: about 1 to 1.5 windows (guess from that calibration, not measured).
With auto-resume off it stops at a limit and waits for Chris.
