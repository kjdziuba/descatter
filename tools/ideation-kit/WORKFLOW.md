# WORKFLOW: stages, roster, models, effort, budgets

Two questions, five independent agents each, a cross-talk round inside each
group of five, a convergence note per group, independent checks of the
survivors, and finally (after Chris says go) a synthesis of where Q1 and Q2
meet.

```
Stage 0  context check (1 agent)                        -> GATE G1
Stage 1  round 1: 5 x Q1 + 5 x Q2, fully independent
Stage 2  round 2: cross-talk inside each group of 5
         + 1 convergence moderator per group             -> GATE G2
Stage 3  checks: prior-art hunters (Q1 survivors),
         reality checks (Q2 survivors)                  -> GATE G3
Stage 3b (optional) gap round: 1 designer per chosen Q1 gap,
         + 1 fresh prior-art re-check per design        -> GATE G3b
Stage 4  where Q1 and Q2 meet (1 synthesis agent)
         + 1 red-team reader of the synthesis
```

## Models and effort per stage

Pinned ids: Opus 5.5 = `claude-opus-5-5` (Agent tool: `opus`);
Fable 5.2 = `claude-fable-5-2` (Agent tool: `fable`).

Why this split: Fable 5.2 scores clearly higher than Opus 5.5 on hard
reasoning and long research tasks (Humanity's Last Exam, Remote Labor Index,
Terminal-Bench-Science in third-party summaries of its system card), so it does
the thinking: ideation, critique, synthesis. Literature checking is
search-heavy and benefits less from the stronger model, while Opus 5.5 at the
highest effort is cheaper per tool call and strong on knowledge work, so it
does the checks. Different models in the generator and the checker also reduce
shared blind spots.

| Stage | Agents | quality (default) | economy |
|---|---|---|---|
| 0 context check | 1 | Opus 5.5, effort high | Opus 5.5, high |
| 1 round 1 (Q1, Q2) | 10 | **Fable 5.2, effort max** | Opus 5.5, high |
| 2 cross-talk | 10 | Fable 5.2, effort xhigh | Opus 5.5, high |
| 2 moderators | 2 | Fable 5.2, effort max | Opus 5.5, xhigh |
| 3 prior-art hunters (Q1) | 6 | Opus 5.5, effort max | 3 x Opus 5.5, xhigh |
| 3 reality checks (Q2) | 3 | Opus 5.5, effort max | 2 x Opus 5.5, xhigh |
| 3b gap designers (Q1) | 1 per chosen gap (default 4) | **Fable 5.2, effort max** | Opus 5.5, xhigh |
| 3b re-check of each design | 1 per gap | Opus 5.5, effort max | Opus 5.5, xhigh |
| 4 synthesis | 1 | Fable 5.2, effort max | Opus 5.5, max |
| 4 red-team of synthesis | 1 | Opus 5.5, effort max | (skipped) |
| explainer (at G1, G2, G3, end) | 4 | Opus 5.5, high | Opus 5.5, high |
| orchestrator (main session) | 1 | Opus 5.5, high | Opus 5.5, medium |

## Budgets (per agent)

Budgets are "timeboxes" in tool calls and words. They stop an agent from
wandering and keep outputs comparable. Wall-clock times are what to expect,
not hard limits.

| Stage | Tool calls | Output words | Expected wall time |
|---|---|---|---|
| 0 context check | <= 25 | <= 1,200 | 10 min |
| 1 round 1 | <= 45 (quality) / 25 (economy) | <= 3,000 | 25-45 min |
| 2 cross-talk | <= 15 | <= 1,800 | 10-20 min |
| 2 moderator | <= 10 | <= 2,500 | 10-15 min |
| 3 prior-art hunter | <= 50 | <= 1,500 | 20-40 min |
| 3 reality check | <= 30 | <= 1,500 | 15-25 min |
| 3b gap designer | <= 50 | <= 2,500 | 30-45 min |
| 3b re-check | <= 50 | <= 1,500 | 20-40 min |
| 4 synthesis | <= 20 | <= 4,000 | 20-30 min |
| 4 red-team | <= 30 | <= 1,500 | 15-20 min |
| explainer | <= 5 | <= 300 gist + 500 plain | 3-5 min |

## Stage 0: context check (GATE G1)

- Prompt: `prompts/stages/s0_context_check.md` + all of `context/`.
- Output: `outputs/00_context_questions.md` (template `templates/context_check.md`).
- Purpose: find contradictions, stale facts and gaps in the context pack, and
  turn them into at most 12 short questions for Chris. Chris's answers are
  appended to `outputs/99_answers_from_chris.md` before Stage 1, and that file is
  then given to every later agent.

## Stage 1: round 1, independent (no gate between Q1 and Q2; run Q1's 5, then Q2's 5)

Each agent: `prompts/common_rules.md` + `prompts/round1/<role>.md` + its
context dose + `templates/round1.md`.

**Context dose.** Blank-sheet thinking needs some agents not to be anchored on
the existing projects. So:
- FULL = every file in `context/` (+ `outputs/99_answers_from_chris.md`);
- ASSETS = only `01_phd_and_goals.md`, `05_datasets.md`, `06_lab_and_resources.md`,
  `outputs/99_answers_from_chris.md` (no project histories).

### Q1 roster (the ML-novelty problem)

| id | role file | stance | dose |
|---|---|---|---|
| Q1-A | `q1_A_ml_theorist.md` | Starts from open problems in ML theory and methods; asks which ones spectroscopy can test better than any other domain | ASSETS |
| Q1-B | `q1_B_data_first.md` | Starts from what is unusual in the lab's data (paired instruments, physics simulators, sizes, labels) and asks what new ML only that data enables | FULL |
| Q1-C | `q1_C_contrarian.md` | Starts from what the field believes that is probably wrong, and from our own failures (shortcut learning, cross-sensor collapse) | FULL |
| Q1-D | `q1_D_outsider.md` | A researcher from another field (cryo-EM, astronomy, remote sensing, genomics, NLP) transplanting a method or a problem | ASSETS |
| Q1-E | `q1_E_futurist.md` | Asks what the ML community will care about in 2028-2030 and where spectroscopy is the best testbed for it | ASSETS |

### Q2 roster (achieving the PhD goals)

| id | role file | stance | dose |
|---|---|---|---|
| Q2-A | `q2_A_completion.md` | Completion strategist: a strong thesis submitted on time with the least risk | FULL |
| Q2-B | `q2_B_impact.md` | Citation and impact maximiser: what kinds of output get widely cited in this field and in ML | FULL |
| Q2-C | `q2_C_examiner.md` | The viva examiner and the reviewer: what will be attacked, what story holds together | FULL |
| Q2-D | `q2_D_career.md` | Long view: the PhD as the launch of a research career (academic or industry) | FULL |
| Q2-E | `q2_E_economist.md` | Time and resource economist: hours, GPU, parallel commitments; what to stop | FULL |

Outputs: `outputs/q1/r1/Q1-A.md` ... `outputs/q2/r1/Q2-E.md`.

At GATE G1 the orchestrator writes Chris's answers to the Stage 0 questions,
verbatim, into `outputs/99_answers_from_chris.md`.

## Stage 2: cross-talk and convergence (GATE G2)

**Cross-talk** (10 agents, same stance as in round 1; same model family):
each agent gets `prompts/common_rules.md` + its own round-1 role file +
`prompts/stages/s2_crosstalk.md` + the same context dose as in round 1 + its
own round-1 output + the four peers' round-1 outputs from its own group (never
the other question) + `templates/round2.md`. Cross-talk is run as one fresh
agent per stance reading the others' files (agents cannot message each other
live); a second cross-talk round is not planned, because one round of
critique captures most of the gain and a second mostly produces agreement. Outputs: `outputs/q1/r2/Q1-A.md` etc.

**Moderator** (1 per group): gets all 10 files of its group (r1 + r2) +
`prompts/stages/s2_moderator.md` + `templates/moderator.md`. It ranks, merges
duplicates, keeps dissent, and picks the survivors that go to Stage 3:
up to 6 for Q1, up to 3 for Q2. Outputs: `outputs/q1/shortlist.md`,
`outputs/q2/shortlist.md`.

GATE G2: Chris reads both shortlists. He may add one idea of his own to each
list, or veto one, by writing in `outputs/q*/chris_notes.md`.

## Stage 3: independent checks (GATE G3)

- Q1: one **prior-art hunter** per survivor (`prompts/stages/s3_prior_art.md`,
  `templates/prior_art.md`). Its only job is to find the idea already done.
  Output `outputs/q1/checks/<idea_id>.md`.
- Q2: one **reality check** per survivor (`prompts/stages/s3_reality.md`,
  `templates/reality.md`): timeline, dependencies, what would make it fail.
  Output `outputs/q2/checks/<idea_id>.md`.
- Hunters get the survivor's text and FULL context; they do not get the
  agents' discussion.

## Stage 3b (optional): gap round (GATE G3b)

Added Dec 21 after the first run: every Q1 idea came back INCREMENTAL or
ALREADY DONE, because ideas were generated before the literature was read and
nobody revised an idea after its check. This stage closes that loop.

- Runs only if `outputs/gates/GAP_ROUND` exists when G3 is passed. The file
  lists Q1 survivor ids, one per line. If it is empty: every survivor whose
  check verdict is INCREMENTAL. If the file is missing, go straight to Stage 4.
- **Designer** per chosen id: `prompts/common_rules.md` +
  `prompts/stages/s3b_gap.md` + the survivor's shortlist entry + its check
  + FULL context + `outputs/99_answers_from_chris.md` +
  `outputs/chris_hunches.md` if present + `templates/gap.md`.
  Output `outputs/q1/gaps/GAP-<id>.md`. Designers run in parallel and do not
  see each other.
- **Re-check** per design: a fresh prior-art hunter
  (`prompts/stages/s3_prior_art.md`, `templates/prior_art.md`) that gets ONLY
  the "Gap statement" and "Model spec" sections, not the designer's own
  search log. Output `outputs/q1/gaps/checks/GAP-<id>.md`.
- Then GATE G3b (explainer brief as at every gate). Stage 4 reads these files too.

## Stage 4: where Q1 and Q2 meet

- **Synthesis** (`prompts/stages/s4_synthesis.md`, `templates/synthesis.md`):
  reads both shortlists, all Stage 3 checks, `chris_notes.md`, FULL context.
  Builds the Q1 x Q2 matrix, says where they meet and where they do not, and
  recommends at most three paths, each with a first month of work.
  Output `outputs/final/synthesis.md`.
- **Red-team** (`prompts/stages/s4_redteam.md`): reads only the synthesis and
  the checks; lists unsupported claims, ignored dissent and wrong facts.
  Output `outputs/final/redteam.md`.
- The orchestrator then prints both paths and stops. The run is finished.

## Explainer (at every gate and at the end)

Prompt: `prompts/stages/explain.md` + `EXPLAIN_LOG.md` + the outputs of the
stage just finished (at the end: synthesis + red-team). It writes a gist-style
brief (Chris's /gist and /caveman format) and a plain brief (his /plain format)
to `outputs/gates/`. Chris's one-line feedback on each brief goes into
`EXPLAIN_LOG.md`, which persists across runs, so every later brief (and every
later run of this kit) starts from what worked for him. At the end it also
writes `outputs/gates/explain_lessons.md` with suggested edits to his
/caveman and /gist skills (suggestions only).

## Resume after a usage limit

- Runner: `./run.sh` (on a Mac: `caffeinate -i ./run.sh`) runs the
  orchestrator headless. When the run stops without a gate (usage limit,
  network, crash): with auto-resume OFF (default) it stops and waits for Chris
  to run `./run.sh`; with auto-resume ON (`./auto.sh on`) it waits `WAIT_MIN`
  minutes (default 30) and resumes, up to `MAX_TRIES` (default 14, i.e. 7 h). At a gate it
  pauses with a desktop notification; `./go.sh G2` approves, `./run.sh` continues.
- Interactive: in a new session in this folder, paste `LAUNCH_PROMPT.md` or type `resume`.
- Either way: an agent whose output passes `tools/status.py --check` is never
  re-run; at most the agents in flight when the limit hit are repeated.

## Reading the agents' chats

`run.sh` starts `tools/watch_transcripts.sh`, which every 2 minutes turns the
Claude Code session logs of this folder (`~/.claude/projects/...`) into
readable Markdown, one file per agent and stage, in `outputs/transcripts/`
(prompt, thinking where the log keeps it, messages, tool calls, shortened tool
results), and refreshes `outputs/STATUS.md`, which links each output and its chat.
It only reads the logs, so it cannot disturb the run.

## Output conventions (all agents)

- Markdown with a YAML header: `agent_id`, `stage`, `question`, `model`,
  `effort`, `tool_calls_used`, `words`, `date`.
- Every literature claim carries a DOI or arXiv id and a verification mark:
  `[verified: <how>]` (seen on a publisher, PubMed, arXiv or Crossref page in
  this session) or `[unverified]`.
- Every claim about our data or results cites a `context/` file and section.
- Numbers about our data that are not in `context/` are forbidden.
