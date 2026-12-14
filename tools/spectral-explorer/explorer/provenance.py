"""Session log: every preprocessing setting that was applied and viewed.

descatter's rule is "never re-tune after seeing a result unless the re-tuned run
is logged as a new, labelled analysis". An interactive tool makes silent
re-tuning easy, so it writes down everything it showed you.
"""
from __future__ import annotations

import json
import platform
import subprocess
import time
from pathlib import Path

LOG_DIR = Path.home() / ".spectral-explorer" / "logs"


def git_state(repo: Path) -> dict:
    try:
        commit = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                                capture_output=True, text=True, timeout=5).stdout.strip()
        dirty = bool(subprocess.run(["git", "-C", str(repo), "status", "--porcelain"],
                                    capture_output=True, text=True, timeout=5).stdout.strip())
        return {"commit": commit or None, "dirty": dirty}
    except Exception:
        return {"commit": None, "dirty": None}


class SessionLog:
    def __init__(self, log_dir: Path = LOG_DIR):
        log_dir.mkdir(parents=True, exist_ok=True)
        self.path = log_dir / time.strftime("session_%Y%m%d_%H%M%S.jsonl")
        self.git = git_state(Path(__file__).resolve().parents[1])
        self.write("start", host=platform.node(), python=platform.python_version(), git=self.git)

    def write(self, event: str, **kw) -> dict:
        rec = {"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "event": event, **kw}
        with open(self.path, "a") as f:
            f.write(json.dumps(rec, default=str) + "\n")
        return rec

    def read(self) -> list[dict]:
        return [json.loads(line) for line in self.path.read_text().splitlines()]
