"""Per-pixel scalar layers. Each returns an (N,) float32 over tissue pixels."""
from __future__ import annotations

import numpy as np
from scipy import ndimage


def nearest(wn: np.ndarray, v: float) -> int:
    return int(np.argmin(np.abs(wn - v)))


def band(X: np.ndarray, wn: np.ndarray, v: float) -> np.ndarray:
    return X[:, nearest(wn, v)].astype(np.float32)


def ratio(X, wn, v1, v2) -> np.ndarray:
    den = X[:, nearest(wn, v2)]
    return (X[:, nearest(wn, v1)] / np.where(np.abs(den) < 1e-9, np.nan, den)).astype(np.float32)


def area(X, wn, lo, hi) -> np.ndarray:
    sel = (wn >= lo) & (wn <= hi)
    if sel.sum() < 2:
        return np.full(len(X), np.nan, np.float32)
    return np.trapezoid(X[:, sel], wn[sel], axis=1).astype(np.float32)


def peak_position(X, wn, lo=1600.0, hi=1700.0, minimum=False) -> np.ndarray:
    """Sub-channel peak position by parabolic interpolation around the arg-max
    (or arg-min, for second-derivative spectra) inside [lo, hi]."""
    sel = np.flatnonzero((wn >= lo) & (wn <= hi))
    if len(sel) < 3:
        return np.full(len(X), np.nan, np.float32)
    Y = X[:, sel]
    if minimum:
        Y = -Y
    k = np.clip(Y.argmax(1), 1, len(sel) - 2)
    r = np.arange(len(Y))
    y0, y1, y2 = Y[r, k - 1], Y[r, k], Y[r, k + 1]
    den = y0 - 2 * y1 + y2
    off = np.where(np.abs(den) > 1e-12, 0.5 * (y0 - y2) / den, 0.0)
    off = np.clip(off, -1, 1)
    step = np.interp(k + off, np.arange(len(sel)), wn[sel])
    return step.astype(np.float32)


def spectral_angle(X, ref) -> np.ndarray:
    """Angle (degrees) to a reference spectrum. Blind to multiplicative scaling
    (thickness), sensitive to shape (chemistry, and scatter-induced distortion)."""
    num = X @ ref
    den = np.linalg.norm(X, axis=1) * np.linalg.norm(ref) + 1e-12
    return np.degrees(np.arccos(np.clip(num / den, -1, 1))).astype(np.float32)


def edge_distance(mask: np.ndarray, tissue_idx: np.ndarray) -> np.ndarray:
    """Distance (pixels) from each tissue pixel to the nearest non-tissue pixel."""
    d = ndimage.distance_transform_edt(mask)
    return d.ravel()[tissue_idx].astype(np.float32)


class FrozenPCA:
    """PCA fitted once and then held fixed, so that A/B comparisons move points
    in the same coordinate system instead of re-rotating the axes."""

    def __init__(self, X: np.ndarray, k: int = 6, max_fit: int = 50000, seed: int = 0):
        rng = np.random.default_rng(seed)
        idx = rng.choice(len(X), min(max_fit, len(X)), replace=False)
        Xf = X[idx].astype(np.float64)
        self.mean = Xf.mean(0)
        _, S, Vt = np.linalg.svd(Xf - self.mean, full_matrices=False)
        self.components = Vt[:k]
        self.explained = (S[:k] ** 2 / (S**2).sum()).astype(float)
        self.n_features = X.shape[1]

    def transform(self, X: np.ndarray) -> np.ndarray:
        if X.shape[1] != self.n_features:
            raise ValueError("channel grid changed since the projection was fitted: refit PCA")
        return ((X - self.mean) @ self.components.T).astype(np.float32)


def entropy(P: np.ndarray) -> np.ndarray:
    P = np.clip(P, 1e-12, 1)
    return (-(P * np.log(P)).sum(1) / np.log(P.shape[1])).astype(np.float32)


def margin(P: np.ndarray) -> np.ndarray:
    s = np.sort(P, 1)
    return (s[:, -1] - s[:, -2]).astype(np.float32)


def tissue_density(mask: np.ndarray, tissue_idx: np.ndarray, size: int = 9) -> np.ndarray:
    """Fraction of tissue (not air/holes) in a size x size window: a direct
    measure of how 'dense' the neighbourhood is."""
    d = ndimage.uniform_filter(mask.astype(np.float32), size)
    return d.ravel()[tissue_idx].astype(np.float32)
