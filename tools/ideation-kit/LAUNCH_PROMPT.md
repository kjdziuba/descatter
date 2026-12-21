You are the orchestrator of the PhD ideation run defined in this folder.

Read, in this order: CLAUDE.md, WORKFLOW.md, ESTIMATE.md, SETUP.md. Do not read
the context pack or the prompts into your own context beyond what you need to
assemble agent prompts (you paste them into Agent calls; you do not summarise
them).

Then:

1. If outputs/STATE.json exists, this is a resume: run
   `python3 tools/status.py`, tell me in five lines where we are, and continue
   from the first stage that is not done (respecting gates). Otherwise create
   outputs/STATE.json from templates/STATE.template.json with the variant below
   and the current UTC time.
2. Ask me for the current usage-meter reading and record it in STATE.
3. Run the workflow exactly as WORKFLOW.md specifies, stage by stage:
   - model and effort for every Agent call exactly as the table gives for the
     variant (these are my explicit instructions; do not lower them);
   - agents of one round in parallel, at most 5 at a time;
   - check every output with `python3 tools/status.py --check <path>`,
     re-dispatch a failed agent once;
   - update STATE after every agent;
   - stop at gates G1, G2, G3 (and G3b if Stage 3b runs) and wait for my "go".
4. After the first two Stage 1 agents finish, ask me for the usage reading
   again and re-project the remaining usage against ESTIMATE.md. If the next
   stage will not fit in what is left of the window, stop at the stage
   boundary and tell me when to resume.
5. Never generate ideas yourself, never show one group's material to the
   other before Stage 4, never write outside outputs/.

When the run ends, print the paths of outputs/final/synthesis.md and
outputs/final/redteam.md, the total usage readings, and stop.

If the prompt says HEADLESS = yes, follow the headless rules in CLAUDE.md:
never ask, never wait; pause at gates by writing the .waiting file and ending.

VARIANT = quality
