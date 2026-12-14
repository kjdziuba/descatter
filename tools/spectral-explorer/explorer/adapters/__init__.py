"""Adapters: each turns files on disk into explorer Cubes.

To add a dataset type, write a module with
    def discover(root: Path) -> list[tuple[str, str, Callable[[], Cube]]]
returning (cube_id, human label, loader) for every cube found under root, and
add it to ADAPTERS below. Loaders must be lazy: discovery should only glob.
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from ..cube import Cube
from . import pcuk, standard, synthetic, tokenization

ADAPTERS = [synthetic, standard, pcuk, tokenization]


def discover(roots: list[Path]) -> dict[str, tuple[str, Callable[[], Cube]]]:
    found: dict[str, tuple[str, Callable[[], Cube]]] = {}
    for mod in ADAPTERS:
        for root in roots if mod is not synthetic else [Path(".")]:
            if mod is not synthetic and not root.exists():
                continue
            for cid, label, loader in mod.discover(root):
                found.setdefault(cid, (label, loader))
    return found
