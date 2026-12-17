#!/usr/bin/env python3
"""Turn Claude Code session logs of this run into readable Markdown chats.

Claude Code keeps each session (and each subagent) as a JSONL file under
~/.claude/projects/<this folder, with / replaced by ->/. This script finds the
ones belonging to this kit folder, names each after the agent it ran (from the
"Write your answer to <path>" line in its prompt), and writes
outputs/transcripts/<agent>.md: prompt, thinking (where the log keeps it),
messages, tool calls and shortened tool results. Read-only on the logs.

  python3 tools/transcripts.py            # convert everything once
Standard library only; works on Python 3.6+.
"""
import json, os, re, sys
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
OUT = KIT / "outputs" / "transcripts"
RESULT_CHARS = 1500

def project_dirs():
    base = Path(os.environ.get("CLAUDE_CONFIG_DIR", str(Path.home() / ".claude"))) / "projects"
    key = re.sub(r"[^A-Za-z0-9]", "-", str(KIT))
    return [d for d in base.glob("*") if d.is_dir() and d.name.startswith(key)] if base.exists() else []

def blocks(msg):
    c = (msg or {}).get("content")
    if isinstance(c, str):
        return [{"type": "text", "text": c}]
    return c if isinstance(c, list) else []

def short(s, n=RESULT_CHARS):
    s = s if isinstance(s, str) else json.dumps(s, ensure_ascii=False)
    return s if len(s) <= n else s[:n] + "\n... [%d more characters]" % (len(s) - n)

def result_text(b):
    c = b.get("content")
    if isinstance(c, list):
        return "\n".join(x.get("text", "") for x in c if isinstance(x, dict) and x.get("type") == "text")
    return c if isinstance(c, str) else json.dumps(c, ensure_ascii=False)

def convert(path):
    rows = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try: rows.append(json.loads(line))
        except ValueError: pass
    rows = [r for r in rows if r.get("type") in ("user", "assistant")]
    if not rows:
        return None, None
    first = " ".join(b.get("text", "") for b in blocks(rows[0].get("message")) if b.get("type") == "text")
    m = re.search(r"Write your answer to\s+`?([^\s`]+\.md)", first)
    rel = m.group(1).split("outputs/", 1)[-1] if m else ""
    name = rel[:-3].replace("/", "_") if m else ("orchestrator_" + path.stem[:8])
    stage = (rel.rsplit("/", 1)[0] if "/" in rel else "stage0") if m else "orchestrator"
    model = next((r["message"].get("model") for r in rows if r.get("type") == "assistant" and r.get("message", {}).get("model")), "?")
    md = ["# Transcript: %s" % name, "", "Stage/folder: `%s` | model: `%s` | log: `%s` | turns: %d" % (stage, model, path.name, len(rows)), ""]
    for i, r in enumerate(rows):
        who = r["type"]
        for b in blocks(r.get("message")):
            t = b.get("type")
            if t == "text" and b.get("text", "").strip():
                if who == "user" and i == 0:
                    md += ["<details><summary><b>Prompt given to the agent</b> (%d characters)</summary>" % len(b["text"]), "", b["text"], "", "</details>", ""]
                else:
                    md += ["**%s:**" % ("Agent" if who == "assistant" else "Input"), "", b["text"], ""]
            elif t == "thinking":
                th = b.get("thinking", "")
                md += (["<details><summary>Thinking</summary>", "", th, "", "</details>", ""] if th.strip()
                       else ["_(thinking not kept in the log)_", ""])
            elif t == "redacted_thinking":
                md += ["_(thinking redacted in the log)_", ""]
            elif t == "tool_use":
                md += ["**Tool call `%s`:**" % b.get("name"), "", "```", short(b.get("input"), 800), "```", ""]
            elif t == "tool_result":
                md += ["<details><summary>Tool result</summary>", "", "```", short(result_text(b)), "```", "", "</details>", ""]
    return name, "\n".join(md) + "\n"

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    n = 0
    for d in project_dirs():
        for p in sorted(d.rglob("*.jsonl"), key=lambda x: x.stat().st_mtime):
            name, text = convert(p)
            if not name:
                continue
            target = OUT / (name + ".md")
            if target.exists() and name.startswith("orchestrator_") is False and target.read_text(encoding="utf-8", errors="replace").count("\n") > text.count("\n"):
                continue  # keep the longer transcript if an agent was re-dispatched
            target.write_text(text, encoding="utf-8")
            n += 1
    print("wrote %d transcripts to %s" % (n, OUT.relative_to(KIT)))

if __name__ == "__main__":
    main()
