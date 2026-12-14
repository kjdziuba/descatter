"""The one data format every adapter produces.

A Cube is a hyperspectral image plus optional per-pixel annotations. Adapters
(explorer/adapters/*) turn instrument- or project-specific files into a Cube;
everything downstream (preprocessing, layers, server) only sees Cubes.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np


@dataclass
class Cube:
    id: str                                  # unique, e.g. "pcuk:s10_c048"
    spectra: np.ndarray                      # (H, W, B) float32, absorbance
    wn: np.ndarray                           # (B,) cm^-1, ascending
    mask: np.ndarray                         # (H, W) bool, True = tissue
    labels: np.ndarray | None = None         # (H, W) int; -1 = unlabelled
    label_names: list[str] = field(default_factory=list)
    group: str = ""                          # core / slide / patient id, for leakage-safe splits
    sensor: str = ""                         # instrument, e.g. "Agilent FTIR", "Bruker QCL"
    rgb: np.ndarray | None = None            # (H, W, 3) uint8, registered visible / H&E image
    probs: np.ndarray | None = None          # (H, W, K) external model probabilities
    default_cut: list[tuple[float, float]] = field(default_factory=list)  # e.g. wax, CO2
    source_files: list[str] = field(default_factory=list)
    notes: str = ""

    def __post_init__(self) -> None:
        self.spectra = np.asarray(self.spectra, dtype=np.float32)
        self.wn = np.asarray(self.wn, dtype=np.float64)
        if self.wn[0] > self.wn[-1]:                       # store ascending
            self.wn = self.wn[::-1].copy()
            self.spectra = self.spectra[..., ::-1].copy()
        H, W, B = self.spectra.shape
        if self.wn.shape != (B,):
            raise ValueError(f"wn has {self.wn.shape}, spectra has {B} bands")
        self.mask = np.asarray(self.mask, dtype=bool)
        if self.mask.shape != (H, W):
            raise ValueError(f"mask {self.mask.shape} != image {(H, W)}")
        if self.labels is not None:
            self.labels = np.asarray(self.labels, dtype=np.int32)
            if self.labels.shape != (H, W):
                raise ValueError("labels shape must match image")
        if self.probs is not None and self.probs.shape[:2] != (H, W):
            raise ValueError("probs shape must match image")
        if self.rgb is not None and self.rgb.shape[:2] != (H, W):
            raise ValueError("rgb shape must match image")

    @property
    def shape(self) -> tuple[int, int]:
        return self.spectra.shape[0], self.spectra.shape[1]

    @property
    def tissue_idx(self) -> np.ndarray:
        """Flat (row-major) indices of tissue pixels."""
        return np.flatnonzero(self.mask.ravel())

    def tissue_spectra(self) -> np.ndarray:
        return self.spectra.reshape(-1, self.spectra.shape[2])[self.tissue_idx]

    def file_hashes(self) -> dict[str, str]:
        out = {}
        for f in self.source_files:
            p = Path(f)
            if p.is_file():
                out[str(p)] = sha256_file(p)
        return out


_hash_cache: dict[tuple[str, float, int], str] = {}


def sha256_file(path: Path, chunk: int = 1 << 22) -> str:
    st = path.stat()
    key = (str(path), st.st_mtime, st.st_size)
    if key not in _hash_cache:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            while b := f.read(chunk):
                h.update(b)
        _hash_cache[key] = h.hexdigest()
    return _hash_cache[key]


def save_standard(cube: Cube, path: str | Path) -> None:
    """Write a Cube as a standard explorer .npz (the format to export rat lung etc. into)."""
    arrs = dict(spectra=cube.spectra, wn=cube.wn, mask=cube.mask,
                label_names=np.array(cube.label_names, dtype=str),
                meta=np.array([cube.group, cube.sensor, cube.notes], dtype=str))
    if cube.labels is not None:
        arrs["labels"] = cube.labels
    if cube.rgb is not None:
        arrs["rgb"] = cube.rgb
    if cube.probs is not None:
        arrs["probs"] = cube.probs.astype(np.float32)
    if cube.default_cut:
        arrs["default_cut"] = np.array(cube.default_cut, dtype=np.float64)
    np.savez_compressed(path, **arrs)
