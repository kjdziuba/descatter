"""Preprocessing pipeline, vectorised over all tissue pixels.

Fixed order (the conventional one for IR tissue spectra):
    crop -> cut regions (wax, CO2) -> EMSC (optional, on absorbance)
    -> Savitzky-Golay smooth/derivative (per contiguous segment) -> normalise

EMSC follows Kohler et al., Appl. Spectrosc. 2005 (polynomial EMSC) and the
Mie extension of Kohler et al., Appl. Spectrosc. 2008 (doi:10.1366/000370208784909562),
here with a van de Hulst extinction basis and NO Kramers-Kronig term. It is a
fast, single-pass diagnostic, not RMieS-EMSC. Use descatter for the real thing.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

import numpy as np
from scipy.signal import hilbert, savgol_filter


@dataclass
class Settings:
    wn_min: float = 950.0
    wn_max: float = 1800.0
    cut: list[tuple[float, float]] | None = None  # None -> the cube's default_cut
    emsc: bool = True
    emsc_poly: int = 2
    emsc_mie: int = 0             # number of Mie basis components (0 = plain EMSC)
    emsc_dispersive: bool = True  # add the Kramers-Kronig (Hilbert) partner of the reference
    emsc_ref: str = "median"       # "mean" | "median" | "row:<tissue row>" (server maps pixel:<flat> to row:)
    sg_window: int = 0            # 0 = off; odd number of channels
    sg_poly: int = 2
    sg_deriv: int = 0
    norm: str = "none"            # none | vector | snv | amide1 | minmax

    @classmethod
    def from_dict(cls, d: dict) -> "Settings":
        known = {k: v for k, v in d.items() if k in cls.__dataclass_fields__}
        s = cls(**known)
        if s.cut is not None:
            s.cut = [tuple(map(float, c)) for c in s.cut]
        return s

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Result:
    wn: np.ndarray                 # (B',) processed grid
    X: np.ndarray                  # (N, B') processed tissue spectra
    absorb: np.ndarray             # (N, B') absorbance after crop/cut, before EMSC
    corrected: np.ndarray | None   # (N, B') EMSC-corrected absorbance (before SG/norm)
    coef: dict[str, np.ndarray] = field(default_factory=dict)  # per-pixel EMSC terms
    ref: np.ndarray | None = None
    segments: list[slice] = field(default_factory=list)


def channel_keep(wn: np.ndarray, s: Settings, default_cut) -> np.ndarray:
    keep = (wn >= s.wn_min) & (wn <= s.wn_max)
    for lo, hi in (s.cut if s.cut is not None else default_cut):
        keep &= ~((wn >= lo) & (wn <= hi))
    if keep.sum() < 8:
        raise ValueError("fewer than 8 channels left after crop/cut")
    return keep


def segments(wn: np.ndarray, gap_factor: float = 3.0) -> list[slice]:
    """Contiguous runs of the (possibly cut) grid: never differentiate across a gap."""
    d = np.diff(wn)
    step = np.median(d)
    breaks = np.flatnonzero(d > gap_factor * step) + 1
    edges = [0, *breaks.tolist(), len(wn)]
    return [slice(a, b) for a, b in zip(edges[:-1], edges[1:])]


def van_de_hulst_basis(wn: np.ndarray, keep_out: np.ndarray, n_comp: int) -> np.ndarray:
    """Principal components of van de Hulst extinction curves, orthogonal to the
    columns of keep_out (the reference and the polynomial terms).

    Q_ext(rho) = 2 - (4/rho) sin(rho) + (4/rho^2)(1 - cos(rho)),
    rho = 4 pi a nu (n0 - 1); a = 2-8 um, n0 = 1.1-1.5 (Kohler 2008 ranges).
    Over the fingerprint region these curves are smooth and nearly inside the
    polynomial span, so without orthogonalisation the fit is ill-conditioned and
    the reference coefficient b explodes. Components whose singular value is
    below 1e-3 of the first are dropped, so fewer than n_comp may come back.
    """
    a = np.linspace(2e-4, 8e-4, 10)              # radius in cm
    n0 = np.linspace(1.1, 1.5, 10)
    curves = []
    for ai in a:
        for ni in n0:
            rho = 4 * np.pi * ai * wn * (ni - 1)
            curves.append(2 - 4 / rho * np.sin(rho) + 4 / rho**2 * (1 - np.cos(rho)))
    Q = np.asarray(curves)
    Qo, _ = np.linalg.qr(keep_out)               # orthonormal basis of ref + polynomials
    Q = Q - (Q @ Qo) @ Qo.T
    _, S, Vt = np.linalg.svd(Q, full_matrices=False)
    good = S > 1e-3 * S[0]
    return Vt[:n_comp][good[:n_comp]]


def dispersive_term(ref: np.ndarray, keep_out: np.ndarray) -> np.ndarray:
    """Hilbert transform of the reference: the dispersive (real-index) partner of
    the absorption, the shape RMieS adds around strong bands such as Amide I.
    Orthogonalised against ref + polynomials, unit norm."""
    r = ref - ref.mean()
    pad = len(r)                                  # reflect-pad to tame edge effects
    d = np.imag(hilbert(np.pad(r, pad, mode="reflect")))[pad:-pad]
    Qo, _ = np.linalg.qr(keep_out)
    d = d - Qo @ (Qo.T @ d)
    return d / (np.linalg.norm(d) + 1e-12)


def emsc(A: np.ndarray, wn: np.ndarray, ref: np.ndarray, poly: int, n_mie: int,
         dispersive: bool = False):
    """One least-squares solve for all pixels. Returns corrected spectra and coefficient maps."""
    x = (wn - wn.mean()) / (np.ptp(wn) / 2)      # -> [-1, 1]
    cols = [np.ones_like(x)] + [x**k for k in range(1, poly + 1)]
    names = ["baseline"] + [f"poly{k}" for k in range(1, poly + 1)]
    if n_mie:
        mie = van_de_hulst_basis(wn, np.stack(cols + [ref], 1), n_mie)
        n_mie = len(mie)
        cols += list(mie)
        names += [f"mie{k}" for k in range(1, n_mie + 1)]
    if dispersive:
        cols.append(dispersive_term(ref, np.stack(cols + [ref], 1)))
        names.append("dispersive")
    cols.append(ref)
    names.append("b")
    M = np.stack(cols, 1)                        # (B, p)
    P = np.linalg.pinv(M)                        # (p, B)
    C = A @ P.T                                  # (N, p)
    b = C[:, -1]
    interf = C[:, :-1] @ M[:, :-1].T             # everything except the reference term
    safe_b = np.where(np.abs(b) < 1e-6, np.nan, b)
    corrected = (A - interf) / safe_b[:, None]
    resid = A - C @ M.T
    coef = {"emsc_" + n: C[:, i] for i, n in enumerate(names)}
    coef["emsc_residual_rms"] = np.sqrt((resid**2).mean(1))
    if n_mie:
        mie_part = C[:, 1 + poly:1 + poly + n_mie] @ M[:, 1 + poly:1 + poly + n_mie].T
        # size of the fitted scatter term relative to the chemistry term
        coef["emsc_mie_strength"] = np.linalg.norm(mie_part, axis=1) / (
            np.abs(b) * np.linalg.norm(ref) + 1e-12)
    # Baseline, polynomial and Mie terms are partly collinear, so individual
    # coefficients trade off against each other; their sum is well defined.
    coef["emsc_interference_strength"] = np.linalg.norm(interf, axis=1) / (
        np.abs(b) * np.linalg.norm(ref) + 1e-12)
    if dispersive:
        coef["emsc_dispersive_rel"] = C[:, -2] / (np.abs(b) * np.linalg.norm(ref) + 1e-12)
    base_part = C[:, :1 + poly] @ M[:, :1 + poly].T
    coef["emsc_baseline_strength"] = np.linalg.norm(base_part, axis=1) / (
        np.abs(b) * np.linalg.norm(ref) + 1e-12)
    return corrected.astype(np.float32), {k: v.astype(np.float32) for k, v in coef.items()}


def sg(X: np.ndarray, segs: list[slice], window: int, poly: int, deriv: int) -> np.ndarray:
    out = np.empty_like(X)
    for s in segs:
        n = s.stop - s.start
        w = min(window, n if n % 2 else n - 1)
        if w <= poly:                            # segment too short: leave as zeros/values
            out[:, s] = 0.0 if deriv else X[:, s]
            continue
        out[:, s] = savgol_filter(X[:, s], w, poly, deriv=deriv, axis=1)
    return out


def normalise(X: np.ndarray, wn: np.ndarray, how: str) -> np.ndarray:
    if how == "none":
        return X
    if how == "vector":
        return X / (np.linalg.norm(X, axis=1, keepdims=True) + 1e-12)
    if how == "snv":
        return (X - X.mean(1, keepdims=True)) / (X.std(1, keepdims=True) + 1e-12)
    if how == "minmax":
        lo, hi = X.min(1, keepdims=True), X.max(1, keepdims=True)
        return (X - lo) / (hi - lo + 1e-12)
    if how == "amide1":
        band = (wn >= 1600) & (wn <= 1700)
        if not band.any():
            raise ValueError("amide1 normalisation needs 1600-1700 cm-1 in range")
        return X / (X[:, band].max(1, keepdims=True) + 1e-12)
    raise ValueError(f"unknown normalisation {how!r}")


def run(spectra_tissue: np.ndarray, wn: np.ndarray, s: Settings, default_cut=(),
        ref_override: np.ndarray | None = None) -> Result:
    """ref_override: reuse another cube's EMSC reference so that several cubes share one model."""
    keep = channel_keep(wn, s, default_cut)
    w = wn[keep]
    A = spectra_tissue[:, keep].astype(np.float32)
    segs = segments(w)
    corrected, coef, ref = None, {}, None
    X = A
    if s.emsc:
        if ref_override is not None:
            if len(ref_override) != len(w):
                raise ValueError("reference spectrum is on a different channel grid")
            ref = ref_override
        elif s.emsc_ref == "mean":
            ref = A.mean(0)
        elif s.emsc_ref == "median":
            ref = np.median(A, 0)
        elif s.emsc_ref.startswith("row:"):        # row in the tissue array
            ref = A[int(s.emsc_ref[4:])]
        else:
            raise ValueError(f"unknown emsc_ref {s.emsc_ref!r}")
        corrected, coef = emsc(A.astype(np.float64), w, ref.astype(np.float64),
                               s.emsc_poly, s.emsc_mie, s.emsc_dispersive)
        X = corrected
    if s.sg_window:
        if s.sg_window % 2 == 0:
            raise ValueError("sg_window must be odd")
        X = sg(X, segs, s.sg_window, s.sg_poly, s.sg_deriv)
    X = normalise(X, w, s.norm).astype(np.float32)
    return Result(wn=w, X=X, absorb=A, corrected=corrected, coef=coef, ref=ref, segments=segs)
