"""Stage A verdict, exactly as registered in docs/EXPERIMENTS.md, E4.

    python -m scripts.e4_verdict            # reads results/e4/a_<arm>_s<seed>/
"""

from __future__ import annotations

import json
from pathlib import Path

SEEDS = (0, 1, 2)
GATES = ("size_spread", "fringe", "misregistered")
ERR = "radius_err_pct_median"


def verdict(m: dict[str, list[dict]]) -> dict:
    """``m[arm][seed]`` is the ``final`` block of a run's metrics.json."""
    ratio = [a["clean"][ERR] / b["clean"][ERR] for a, b in zip(m["two"], m["twice"])]
    shuffled = [a["clean"][ERR] / b["clean"][ERR] for a, b in zip(m["shuffled"], m["twice"])]
    cover = [a["clean"]["coverage90_radius"] for a in m["two"]]
    # the control faces a stress only if it can meet it; see STRESSES in e4_train
    stress = {g: [a[g][ERR] / b.get(g, b["clean"])[ERR] for a, b in zip(m["two"], m["twice"])]
              for g in GATES}
    if min(shuffled) < 0.9:
        out = "INVALID"                      # wrong tissue helped: something leaks
    elif max(ratio) > 0.9:
        out = "FAIL"
    elif max(ratio) <= 0.7 and all(0.85 <= c <= 0.95 for c in cover):
        out = "PASS"
    else:
        out = "MIXED"
    broken = [g for g in GATES if max(stress[g]) > 0.9]
    return {"verdict": out, "ratio": ratio, "coverage90": cover, "shuffled_ratio": shuffled,
            "stress_ratio": stress, "stage_b_stopped_by": broken}


def main():
    root = Path(__file__).resolve().parent.parent / "results" / "e4"
    m, steps = {}, set()
    for arm in ("two", "twice", "shuffled"):
        runs = [json.loads((root / f"a_{arm}_s{s}" / "metrics.json").read_text()) for s in SEEDS]
        assert [(r["arm"], r["seed"]) for r in runs] == [(arm, s) for s in SEEDS]
        steps |= {r["steps"] for r in runs}
        m[arm] = [r["final"] for r in runs]
    assert len(steps) == 1, f"arms trained for different lengths: {steps}"
    out = verdict(m)
    (root / "verdict.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
