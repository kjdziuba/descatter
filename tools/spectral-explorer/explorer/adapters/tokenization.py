"""spectral-tokenization processed cores: NPZ with X_raw (H,W,C), wavenumbers,
labels, tissue_mask. X_raw is already baseline-corrected with wax removed, so
only crop/SG/normalise make sense on it (EMSC still runs but read it with care)."""
from pathlib import Path

import numpy as np

from ..cube import Cube

LABEL_MAP = {3: 0, 4: 1, 2: 2}
NAMES = ["Cancer epithelium", "Cancer-associated stroma", "Normal stroma"]


def load(p: Path) -> Cube:
    with np.load(p, allow_pickle=False) as d:
        lab = np.full(d["labels"].shape, -1, np.int32)
        for k, v in LABEL_MAP.items():
            lab[d["labels"] == k] = v
        return Cube(id=f"tok:{p.stem}", spectra=d["X_raw"], wn=d["wavenumbers"],
                    mask=d["tissue_mask"].astype(bool), labels=lab, label_names=NAMES,
                    group=p.stem, sensor="Agilent FTIR (breast TMA)",
                    source_files=[str(p)], notes="spectral-tokenization processed NPZ")


def discover(root: Path):
    out = []
    for p in sorted(root.rglob("*.npz")):
        if p.name.endswith(".explorer.npz"):
            continue
        try:
            with np.load(p, allow_pickle=False) as d:
                if {"X_raw", "wavenumbers", "labels", "tissue_mask"} <= set(d.files):
                    out.append((f"tok:{p.stem}", f"Breast TMA {p.stem}", (lambda p=p: load(p))))
        except Exception:
            continue
    return out
