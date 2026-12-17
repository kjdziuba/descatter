# Stage 0: context check

You check the context pack before ten agents rely on it. You do not generate ideas.

1. Read every file in `context/`. Where pointers to the repos exist and the
   repos are available, open the pointed-to sections and compare.
2. List **contradictions** (two places say different things), **stale facts**
   (a source says something newer), and **gaps** that would change the answers
   to Q1 or Q2 (for example: thesis date, chapter plan, available hours).
3. Turn them into **at most 12 questions for Chris**, each answerable in one
   line, most decision-relevant first. Offer a default answer for each.
4. Do not ask about anything the repos already answer: answer it yourself with
   a pointer.

Budget: <= 25 tool calls, <= 1,200 words.
