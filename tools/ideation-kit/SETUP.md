# SETUP: running the ideation workflow

This file lets you run exactly the same workflow again, in any new session.

## 1. What you need

- **Claude Code** (CLI or desktop app) on a plan with Opus 5.5 and, for the
  quality setting, Fable 5.2. Fable 5.2 draws the weekly allowance faster
  (on Max it may use at most half of the weekly limit); see `ESTIMATE.md`.
- Web access for the agents (WebSearch / WebFetch). PubMed or arXiv connectors
  help but are optional.
- Python 3 (only for `tools/status.py`, standard library only).
- Optional but recommended: read-only clones of the two repos, so agents can
  open the source documents the context pack points to:
  - `https://github.com/kjdziuba/descatter`
  - `https://github.com/kjdziuba/spectral-tokenization`

No data access is needed. The run uses no GPU and reads no raw spectra.
Dataset paths in `context/05_datasets.md` are pointers for the ideas, not inputs.

## 2. Folder layout

Put the kit next to the repos, for example on the Mac:

```
~/Projects/ideation-run/          <- unzip the kit here; start Claude Code here
~/Projects/descatter/             <- existing clone (read-only for this run)
~/Projects/spectral-tokenization/ <- existing clone (read-only for this run)
```

If the repos live elsewhere, edit the two paths at the top of `CLAUDE.md`
("Repo paths"). If they are absent, the run still works from `context/` alone.

In a claude.ai cloud session with both repos attached, unzip the kit into
`/home/user/ideation-run/` and set the repo paths to `/home/user/descatter`
and `/home/user/spectral-tokenization`.

## 3. Session settings (the orchestrator)

1. `cd ~/Projects/ideation-run && claude`
2. Choose the orchestrator's model: `/model` -> **Opus 5.5**, effort **high**.
   The orchestrator only dispatches agents, checks files and keeps STATE; it
   never writes ideas itself, so it does not need the top model. Every agent's
   model and effort are set per call from `WORKFLOW.md` (the `CLAUDE.md` of the
   kit asks for them explicitly).
3. Permission mode: allow WebSearch, WebFetch, Read, Write (inside
   `outputs/` only), and the Agent tool. No Bash beyond `python3 tools/status.py`.
4. Note the usage meter (`/usage`, or Settings > Usage) before starting. You
   will be asked to report it at each checkpoint; this is how the estimate is
   calibrated on your plan.

## 4. Start

Paste the whole of `LAUNCH_PROMPT.md` as the first message.

Optional: choose the variant by adding one line at the end of the prompt:
`VARIANT = quality` (default) or `VARIANT = economy`.

## 5. Checkpoints and resuming across 5-hour windows

The run is cut into stages. After each stage the orchestrator:
- writes `outputs/STATE.json` (what is done, model/effort used, timestamps);
- prints a short summary and stops at the gates marked GATE in `WORKFLOW.md`.

If a window runs out mid-stage, nothing is lost: each agent writes its own
file when finished, and an agent whose file is complete is never re-run.

**With the runner (recommended):** start the run with `caffeinate -i ./run.sh`
instead of pasting the prompt. It runs the orchestrator headless.
- **Auto-resume OFF (default):** if it stops on a usage limit, it notifies you
  and waits. Resume when you choose with `./run.sh`.
- **Auto-resume ON:** `./auto.sh on`. After a limit it waits 30 minutes and
  tries again by itself (up to 7 hours, so it outlasts a window reset).
  `./auto.sh off` switches back; the switch can be flipped while the run is
  going and is checked at every stop. It pauses only at the
three gates, with a Mac notification: read `outputs/gates/G*_brief.md`, then
`./go.sh G2 "optional feedback on the brief"` and `./run.sh` again.
At G1, first write your answers to the questions in
`outputs/99_answers_from_chris.md`.

**Manual:** in a new interactive session in the same folder, paste
`LAUNCH_PROMPT.md` again (it detects `outputs/STATE.json` and continues), or
type `resume`.

The first `./run.sh` stops at G1 after one cheap agent, so it doubles as a
smoke test of permissions and models.

Check progress any time with: `python3 tools/status.py`

## 6. Briefs written for you

At every gate an explainer writes two short briefs in your own formats:
`G*_brief.md` (your /gist and /caveman style) and `G*_brief_plain.md` (your
/plain style). Your one-line feedback ("too long", "lost at the table") goes
into `EXPLAIN_LOG.md`, which is kept between runs, so the briefs adapt to you.
At the end, `explain_lessons.md` suggests edits to your /caveman and /gist skills.

## 7. Gates where you decide

| Gate | After | Your decision |
|---|---|---|
| G1 | Stage 0 (context check) | Confirm or correct `outputs/00_context_questions.md` (facts the kit is unsure about). Go to Stage 1. |
| G2 | Stage 2 (cross-talk + group convergence) | Read the two group shortlists. Optionally add your own idea or veto one. Go to Stage 3. |
| G3 | Stage 3 (prior-art and reality checks) | Go to Stage 4 (where Q1 and Q2 meet), now or in a later session. |

## 8. Reproducing exactly

- Keep this kit folder unchanged (except `EXPLAIN_LOG.md`, which is meant to grow) (or commit it to git and record the commit in
  STATE). The prompts, stances, budgets and templates are the whole recipe.
- Model versions are pinned in `WORKFLOW.md` (`claude-opus-5-5`, `claude-fable-5-2`).
  If they are retired, use the nearest successor and record it in STATE.
- Agents are not deterministic. Two runs will differ in wording; the design
  (independent, then cross-talk, then checks) is what makes the result robust,
  not a fixed seed. Comparing two runs is itself a useful check: ideas that
  appear in both are stronger.
