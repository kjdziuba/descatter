from pathlib import Path

from .. import synth


def discover(root: Path):
    return [(f"synth:g{i}", f"Synthetic core {i} (known scatter at edges)",
             (lambda i=i: synth.make(seed=i, group=f"synth_g{i}"))) for i in range(3)]
