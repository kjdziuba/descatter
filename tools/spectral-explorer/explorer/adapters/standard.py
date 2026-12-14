"""The explorer's own format: *.explorer.npz written by cube.save_standard()."""
from pathlib import Path

import numpy as np

from ..cube import Cube


def load(path: Path) -> Cube:
    with np.load(path, allow_pickle=False) as d:
        meta = d["meta"].tolist() if "meta" in d else ["", "", ""]
        return Cube(
            id=f"std:{path.stem.removesuffix('.explorer')}",
            spectra=d["spectra"], wn=d["wn"], mask=d["mask"],
            labels=d["labels"] if "labels" in d else None,
            label_names=d["label_names"].tolist() if "label_names" in d else [],
            rgb=d["rgb"] if "rgb" in d else None,
            probs=d["probs"] if "probs" in d else None,
            default_cut=[tuple(r) for r in d["default_cut"]] if "default_cut" in d else [],
            group=meta[0], sensor=meta[1], notes=meta[2],
            source_files=[str(path)])


def discover(root: Path):
    return [(f"std:{p.name.removesuffix('.explorer.npz')}", f"{p.name}", (lambda p=p: load(p)))
            for p in sorted(root.rglob("*.explorer.npz"))]
