# Stage 2: cross-talk inside your group

You keep the **same stance** you had in round 1 (your role text is above).
Below are your own round-1 answer and the round-1 answers of the four other
agents in your group, who had different stances and did not see each other.

Do this, in order:
1. **Steelman** the single strongest idea from someone else, in two or three
   sentences, better than they put it.
2. **Attack** each peer's top idea: the most serious flaw (wrong fact,
   prior art they missed, infeasible data, ML novelty that is really just
   application, timeline). Verify facts you challenge; you have up to 15 tool
   calls, use them mostly to check claims, not to start new searches.
3. **Defend or concede** on your own ideas: what changed your mind, what did not.
4. **Merge**: are two or more ideas in the group the same idea in different
   words? Say which.
5. **Revised top three** for the group as you now see it (may include others'
   ideas), with one line each on why.
6. **Model spec** (Chris's feedback after round 1: the ideas were too general;
   what counts in the end is the model that gets built). For the top idea of
   your revised list, specify the model concretely: inputs and their shapes
   (e.g. pixels x wavenumbers, which instruments), architecture (named
   components, rough parameter count), outputs, training objective and losses,
   what it is trained on (which dataset, which split by patient/core), the
   strongest baseline it must beat, the metric and split that decides it, and
   compute on one 32 GB GPU. Say what in the model is new as ML, not just
   applied. If the idea cannot be turned into a model, say so and demote it.
7. **Votes**: give 5 points across all ideas in the group (any split; at most
   2 to your own).

Be specific and short. Agreement is cheap; useful disagreement is the point.
Budget: <= 15 tool calls, <= 1,800 words.
