# PhD ideation kit (v1, 2026-12-17)

A reproducible, multi-agent "blank sheet" ideation run for Krzysztof Dziuba's PhD
(FTIR spectroscopy + machine learning, Gardner group, University of Manchester).

It asks two questions, each to five independent agents with different stances,
lets each group of five critique each other, checks the surviving ideas against
the literature, and only then (after you say go) looks for where the two answers meet.

- **Q1.** What problem sits on the edge of spectroscopy and machine learning but
  needs more novelty in the machine learning than in the spectroscopy, using all
  the data we have, or more?
- **Q2.** What is the best way to achieve the goals of this PhD (finish
  successfully; produce original, widely cited work), given what we have?

| File | What it is |
|---|---|
| `SETUP.md` | How to run it, on any machine, in a fresh session. Read first. |
| `LAUNCH_PROMPT.md` | The one prompt that starts (or resumes) the run. |
| `CLAUDE.md` | Rules the orchestrating session follows (loaded automatically). |
| `WORKFLOW.md` | The design: stages, stances, models, effort, budgets, outputs. |
| `ESTIMATE.md` | How much of a 5-hour window each stage uses, and a cheaper variant. |
| `context/` | Project context pack: PhD, repos, datasets, lab, constraints, open facts. |
| `prompts/` | One prompt per agent role and stage. |
| `templates/` | Output formats every agent must follow. |
| `run.sh`, `go.sh`, `auto.sh` | Runner; gate approval; auto-resume switch (off by default). |
| `EXPLAIN_LOG.md` | Track record of how to explain results to Chris; grows with his feedback. |
| `tools/status.py` | Shows which stages and agents are done; checks output format. |
| `outputs/` | Where the run writes everything (empty in the kit). |

Nothing here runs code on data or touches the GPU. Agents read, search the
literature and write Markdown.
