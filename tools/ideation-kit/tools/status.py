#!/usr/bin/env python3
"""Show progress of the ideation run and check output files.

Usage:
  python3 tools/status.py            # table of every expected output
  python3 tools/status.py --write    # also (re)write outputs/STATUS.md, a live index
  python3 tools/status.py --check F  # exit 0 if F follows its template
Standard library only.
"""
import re, sys
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
OUT = KIT / "outputs"
TPL = KIT / "templates"
LIMITS = {"0": 1200, "1": 3000, "2": 1800, "2m": 2500, "3": 1500, "3b": 2500, "4": 4000}
YAML_KEYS = ["agent_id", "stage", "question", "model", "effort", "tool_calls_used", "words", "date"]
ROLES = ["A", "B", "C", "D", "E"]

def template_for(p: Path):
    s = str(p)
    if p.name == "00_context_questions.md": return "context_check.md", "0"
    if "/r1/" in s: return "round1.md", "1"
    if "/r2/" in s: return "round2.md", "2"
    if p.name == "shortlist.md": return "moderator.md", "2m"
    if "/gaps/checks/" in s: return "prior_art.md", "3"
    if "/gaps/" in s: return "gap.md", "3b"
    if "/checks/" in s: return ("prior_art.md" if "/q1/" in s else "reality.md"), "3"
    if p.name == "synthesis.md": return "synthesis.md", "4"
    if p.name == "redteam.md": return None, "3"
    return None, None

def headings(text):
    return [l.strip() for l in text.splitlines() if l.startswith("## ")]

def check(p: Path):
    problems = []
    if not p.exists():
        return ["missing"]
    text = p.read_text(encoding="utf-8", errors="replace")
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        problems.append("no YAML header")
    else:
        for k in YAML_KEYS:
            if not re.search(rf"^{k}:\s*\S", m.group(1), re.M):
                problems.append(f"YAML key missing: {k}")
    tpl, stage = template_for(p)
    if tpl:
        want = [h for h in headings((TPL / tpl).read_text()) if "(same sub-headings)" not in h]
        have = headings(text)
        missing = [h for h in want if h not in have]
        if missing:
            problems.append("missing headings: " + "; ".join(missing))
    body = text[m.end():] if m else text
    words = len(body.split())
    if stage and words > LIMITS[stage] * 1.15:
        problems.append(f"too long: {words} words > {LIMITS[stage]} (+15% slack)")
    if words < 150:
        problems.append(f"too short: {words} words")
    return problems

def expected():
    e = [OUT / "00_context_questions.md"]
    for q in ("q1", "q2"):
        Q = q.upper()
        e += [OUT / q / "r1" / f"{Q}-{r}.md" for r in ROLES]
        e += [OUT / q / "r2" / f"{Q}-{r}.md" for r in ROLES]
        e += [OUT / q / "shortlist.md"]
        checks = sorted((OUT / q / "checks").glob("*.md")) if (OUT / q / "checks").exists() else []
        e += checks or [OUT / q / "checks" / "(none yet)"]
    if (OUT / "gates" / "GAP_ROUND").exists():
        g = OUT / "q1" / "gaps"
        designs = sorted(g.glob("GAP-*.md")) if g.exists() else []
        for d in designs:
            e += [d, g / "checks" / d.name]
        if not designs:
            e += [g / "(none yet)"]
    e += [OUT / "final" / "synthesis.md", OUT / "final" / "redteam.md"]
    return e

def write_status(rows):
    import json, datetime
    state = {}
    sp = OUT / "STATE.json"
    if sp.exists():
        try: state = json.loads(sp.read_text())
        except Exception: state = {}
    agents = {}
    for sk, st in (state.get("stages") or {}).items():
        for aid, a in (st.get("agents") or {}).items():
            agents[(sk, aid)] = a
    lines = ["# STATUS (live index of the ideation run)", "",
             f"Updated {datetime.datetime.now(datetime.timezone.utc):%Y-%m-%d %H:%M} UTC. Open any file below to peek.", "",
             "| Output | Status | Model / effort | File | Chat |", "|---|---|---|---|---|"]
    for p in rows:
        rel = p.relative_to(OUT) if str(p).startswith(str(OUT)) else p
        aid = p.stem
        srel = str(rel)
        sk = ("s0" if srel.startswith("00_") else "s1" if "/r1/" in srel else "s2" if ("/r2/" in srel or srel.endswith("shortlist.md"))
              else "s3b" if "/gaps/" in srel else "s3" if "/checks/" in srel else "s4" if srel.startswith("final/") else "")
        a = agents.get((sk, aid)) or agents.get((sk, srel)) or {}
        ok = not check(p)
        status = "done" if ok else (a.get("status") or ("todo" if not p.exists() else "in progress / incomplete"))
        me = " / ".join(x for x in (a.get("model"), a.get("effort")) if x) or ""
        link = f"[{rel}]({rel})" if p.exists() else ""
        tr = OUT / "transcripts" / (str(rel)[:-3].replace("/", "_") + ".md")
        chat = f"[chat](transcripts/{tr.name})" if tr.exists() else ""
        lines.append(f"| {rel} | {status} | {me} | {link} | {chat} |")
    orch = sorted((OUT / "transcripts").glob("orchestrator_*.md")) if (OUT / "transcripts").exists() else []
    if orch:
        lines += ["", "Orchestrator chats: " + ", ".join(f"[{o.stem}](transcripts/{o.name})" for o in orch)]
    gates = sorted((OUT / "gates").glob("*")) if (OUT / "gates").exists() else []
    if gates:
        lines += ["", "Gates and briefs: " + ", ".join(f"[{g.name}](gates/{g.name})" for g in gates)]
    (OUT / "STATUS.md").write_text("\n".join(lines) + "\n")

def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--check":
        probs = check(Path(sys.argv[2]))
        print("OK" if not probs else "FAIL: " + " | ".join(probs))
        sys.exit(0 if not probs else 1)
    done = 0
    rows = expected()
    for p in rows:
        probs = check(p)
        ok = not probs
        done += ok
        print(f"{'done' if ok else 'todo':5} {p.relative_to(KIT)}" + ("" if ok or probs == ['missing'] else "   <- " + " | ".join(probs)))
    print(f"\n{done}/{len(rows)} outputs pass their check")
    if "--write" in sys.argv:
        OUT.mkdir(exist_ok=True)
        write_status(rows)
        print("wrote outputs/STATUS.md")

if __name__ == "__main__":
    main()
