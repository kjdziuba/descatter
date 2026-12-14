"""PCUK2023 prostate TMA cores (Zenodo 10.5281/zenodo.17672476, CC BY 4.0).

Expects a folder holding <core>_raw.h5 (/spectra 256x256x1505), <core>.h5
(whose /mask matches the spectra grid; the raw file's /mask does not), and
wavenumbers_raw.npy. See descatter docs/PCUK2023_PREPROCESSING.md.
Measured in paraffin: the default cut removes wax and CO2 bands.
"""
import json
from pathlib import Path

import h5py
import numpy as np
from PIL import Image

from ..cube import Cube

WAX_CO2 = [(1340.0, 1490.0), (2250.0, 2450.0), (2700.0, 3000.0)]
Image.MAX_IMAGE_PIXELS = 200_000_000


def read_annotations(png: Path, shape, mask, names_file: Path):
    """RGB annotation PNG -> integer labels. Every colour other than black/white
    is a class. Names come from pcuk_classes.json ({"#rrggbb": "name"}) next to
    the data if present, otherwise the hex code is used. Colours are indexed in a
    fixed sorted order so that all cores share the same class ids."""
    im = np.asarray(Image.open(png).convert("RGB"))
    if im.shape[:2] != shape:
        im = np.asarray(Image.open(png).convert("RGB").resize(shape[::-1], Image.NEAREST))
    hexes = np.array([f"#{r:02x}{g:02x}{b:02x}" for r, g, b in im.reshape(-1, 3)]).reshape(shape)
    grey = (im[..., 0] == im[..., 1]) & (im[..., 1] == im[..., 2])   # background chemical image
    hexes[grey] = "#000000"
    names = json.loads(names_file.read_text()) if names_file.exists() else {}
    colours = sorted(set(names) | (set(np.unique(hexes)) - {"#000000", "#ffffff"}))
    labels = np.full(shape, -1, np.int32)
    for i, h in enumerate(colours):
        labels[hexes == h] = i
    labels[~mask] = -1
    return labels, [names.get(h, h) for h in colours]


def load(raw: Path) -> Cube:
    core = raw.name.removesuffix("_raw.h5")
    wn = np.load(raw.parent / "wavenumbers_raw.npy", allow_pickle=False)
    with h5py.File(raw, "r") as f:
        spectra = f["spectra"][...]
    files = [str(raw), str(raw.parent / "wavenumbers_raw.npy")]
    pre = raw.parent / f"{core}.h5"
    if pre.exists():
        with h5py.File(pre, "r") as f:
            mask = f["mask"][...].astype(bool)
        files.append(str(pre))
    else:   # published rule: area 1600-1700 after min-to-zero > 2, over channel index
        sel = (wn >= 1600) & (wn <= 1700)
        s = spectra[..., sel]
        mask = (s - s.min(-1, keepdims=True)).sum(-1) > 2
    labels, names, rgb = None, [], None
    ann = raw.parent / f"{core}_annotations.png"
    if ann.exists():
        labels, names = read_annotations(ann, mask.shape, mask, raw.parent / "pcuk_classes.json")
        files.append(str(ann))
    he = raw.parent / f"{core}_he.png"
    if he.exists():   # H&E is 2048^2 for a 256^2 core: box-downsample to the IR grid
        rgb = np.asarray(Image.open(he).convert("RGB").resize(mask.shape[::-1], Image.BOX))
        files.append(str(he))
    return Cube(id=f"pcuk:{core}", spectra=spectra, wn=wn, mask=mask, labels=labels,
                label_names=names, rgb=rgb,
                group=core.split("_")[0],          # slide: cores of one slide share a group
                sensor="Varian/Agilent FTIR (PCUK2023)", default_cut=WAX_CO2,
                source_files=files, notes="PCUK2023 raw, in paraffin")


def discover(root: Path):
    return [(f"pcuk:{p.name.removesuffix('_raw.h5')}", f"PCUK2023 {p.name.removesuffix('_raw.h5')}",
             (lambda p=p: load(p)))
            for p in sorted(root.rglob("*_raw.h5")) if (p.parent / "wavenumbers_raw.npy").exists()]
