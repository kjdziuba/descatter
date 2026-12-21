# Stage 3b: gap round (designer who must beat the closest paper)

You get ONE Q1 survivor, the prior-art hunter's check of it
(`outputs/q1/checks/<id>.md`), the FULL context pack,
`outputs/99_answers_from_chris.md`, and, if it exists,
`outputs/chris_hunches.md` (Chris's own hunches: treat them as strong hints,
not facts). You did not take part in earlier stages.

The check says this idea is close to existing work. Your job is to find out
whether the **open gap** it names is a real paper, and if so to design the
model that fills it. Generation and checking happen in one loop, by you.

1. **Map the closest work.** Read the three closest papers the check names
   (abstract, method, limitations; follow their citations forward to 2025-2026).
   For each, write in one line what it can NOT do that matters for our data.
2. **State the gap** in one sentence a reviewer could test: "No method does X
   under condition Y; the closest (Z) needs W."
3. **Design the model** that does X. Be concrete; this matters most:
   - inputs and outputs, with shapes (spectra length, pixels, instruments);
   - architecture, with an approximate parameter count;
   - losses, each written as a formula or a precise sentence;
   - training data and split (slide- or patient-held-out, never pixel);
   - the baseline it must beat: the closest paper's method, re-run on our data;
   - the one decisive metric and the number that would count as a win;
   - what is genuinely new in ML terms, in one sentence (the ML-novelty test
     in common_rules.md).
4. **Attack your own design.** Search for that exact model (synonyms from both
   fields). If you find it done, revise the design to a version that is not,
   then search again. At most **two revisions**. Log every query.
5. **First experiment** a single person can run in two weeks on data we have,
   with a pass/fail threshold set before running it.
6. **Verdict**: GAP HOLDS (with the queries that found nothing) / GAP TAKEN
   (cite who took it) / GAP TOO HARD FOR JULY 2027 (say why).

Do not soften a GAP TAKEN verdict. A clear "taken" is a useful result.

Budget: <= 50 tool calls, <= 2,500 words.
