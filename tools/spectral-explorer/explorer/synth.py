"""Synthetic test cubes with a known answer, for controls and for development
without real data.

Two tissue classes with different chemistry, smooth thickness variation, and a
scatter term that is strong near tissue edges and absent in the bulk. So:
  positive control: Mie strength and Amide I shift light up at edges;
  negative control: they stay flat in the interior.
"""
from __future__ import annotations

import numpy as np
from scipy import ndimage

from .cube import Cube


def _g(wn, c, w, h):
    return h * np.exp(-0.5 * ((wn - c) / w) ** 2)


def pure_spectra(wn):
    common = (_g(wn, 1545, 18, 0.45) + _g(wn, 1450, 15, 0.08) + _g(wn, 1400, 15, 0.08))
    epi = (common + _g(wn, 1652, 16, 1.0) + _g(wn, 1240, 20, 0.35)
           + _g(wn, 1085, 18, 0.35) + _g(wn, 2925, 20, 0.15))
    stroma = (common + _g(wn, 1660, 18, 1.0) + _g(wn, 1204, 10, 0.18) + _g(wn, 1238, 14, 0.25)
              + _g(wn, 1282, 12, 0.18) + _g(wn, 1338, 10, 0.15) + _g(wn, 1032, 15, 0.22)
              + _g(wn, 2925, 20, 0.08))
    return epi, stroma


def _field(rng, shape, sigma):
    f = ndimage.gaussian_filter(rng.standard_normal(shape), sigma)
    return (f - f.mean()) / f.std()


def make(seed: int = 0, H: int = 128, W: int = 128, group: str = "synth_g0") -> Cube:
    rng = np.random.default_rng(seed)
    wn = np.arange(950.0, 3000.0, 1.93)
    epi, stroma = pure_spectra(wn)

    yy, xx = np.mgrid[0:H, 0:W]
    core = (yy - H / 2) ** 2 + (xx - W / 2) ** 2 < (0.44 * min(H, W)) ** 2
    holes = _field(rng, (H, W), 4) > 1.8
    mask = core & ~holes
    mask = ndimage.binary_opening(mask, iterations=2)

    field = _field(rng, (H, W), 7)
    is_epi = field > 0.0
    frac = 1 / (1 + np.exp(-field * 4))                     # mixing at boundaries
    thick = 0.6 + 0.5 * (_field(rng, (H, W), 12) * 0.3 + 0.5).clip(0, 1)

    dist = ndimage.distance_transform_edt(mask)
    scat = np.exp(-dist / 3.0) * mask                       # 1 at edges, ~0 in bulk

    A_chem = thick[..., None] * (frac[..., None] * epi + (1 - frac[..., None]) * stroma)
    # dispersive distortion (derivative of the chemistry) shifts Amide I at edges
    dA = np.gradient(A_chem, wn, axis=2)
    a_cm = 5e-4
    rho = 4 * np.pi * a_cm * wn * 0.25
    q = 2 - 4 / rho * np.sin(rho) + 4 / rho**2 * (1 - np.cos(rho))
    scatter = scat[..., None] * (0.35 * q[None, None, :] + 6.0 * dA)
    wax = 0.5 * (_g(wn, 1462, 6, 1.0) + _g(wn, 1377, 5, 0.6) + _g(wn, 2850, 8, 2) + _g(wn, 2920, 10, 3))
    baseline = 0.02 + 0.01 * rng.standard_normal((H, W))[..., None]
    A = A_chem + scatter + wax + baseline + 0.004 * rng.standard_normal((H, W, len(wn)))
    A[~mask] = (wax + 0.003 * rng.standard_normal(((~mask).sum(), len(wn)))).astype(np.float32)

    labels = np.full((H, W), -1, np.int32)
    annot = mask & (dist > 4) & (rng.random((H, W)) < 1.0)
    blobs = _field(rng, (H, W), 3) > 0.8
    labels[annot & blobs & is_epi] = 0
    labels[annot & blobs & ~is_epi] = 1

    return Cube(id=f"synth:{group}", spectra=A.astype(np.float32), wn=wn, mask=mask,
                labels=labels, label_names=["epithelium (synthetic)", "stroma (synthetic)"],
                group=group, sensor="synthetic",
                default_cut=[(1340.0, 1490.0), (2250.0, 2450.0), (2700.0, 3000.0)],
                notes="Synthetic: scatter strength = exp(-edge_distance/3). Truth in ground_truth().")


def ground_truth(seed: int = 0, H: int = 128, W: int = 128) -> dict[str, np.ndarray]:
    c = make(seed, H, W)
    dist = ndimage.distance_transform_edt(c.mask)
    return {"scatter": (np.exp(-dist / 3.0) * c.mask), "mask": c.mask}
