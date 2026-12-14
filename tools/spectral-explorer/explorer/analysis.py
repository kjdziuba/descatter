"""Group comparison, edge matching and band assignments.

Pixel-level statistics overstate certainty because neighbouring pixels are
correlated. Confidence intervals here come from a block bootstrap: the image is
cut into square blocks and blocks, not pixels, are resampled.
"""
from __future__ import annotations

import numpy as np

# Approximate, commonly cited mid-IR band assignments for tissue (e.g. Movasaghi
# et al., Appl Spectrosc Rev 2008, doi:10.1080/05704920701829043; Baker et al.,
# Nat Protoc 2014, doi:10.1038/nprot.2014.110). Ranges are deliberately loose:
# treat a name as a hint, not an identification.
BANDS = [
    (1020, 1040, "C–O stretch: glycogen / collagen sugars"),
    (1075, 1090, "PO₂⁻ symmetric: nucleic acids, phospholipids"),
    (1150, 1170, "C–O stretch: glycogen, glycoproteins"),
    (1195, 1212, "collagen (amide III region)"),
    (1225, 1250, "PO₂⁻ asymmetric / amide III"),
    (1275, 1290, "collagen (amide III)"),
    (1330, 1345, "collagen CH₂ wagging"),
    (1385, 1405, "COO⁻ symmetric: fatty acids, amino acids"),
    (1440, 1460, "CH₂/CH₃ bending: lipids, proteins"),
    (1510, 1564, "amide II: protein N–H bend / C–N stretch"),
    (1565, 1595, "COO⁻ asymmetric (side chains); also atmospheric water-vapour lines"),
    (1610, 1640, "amide I: β-sheet"),
    (1640, 1662, "amide I: α-helix / random coil"),
    (1662, 1695, "amide I: turns, antiparallel β"),
    (1730, 1750, "ester C=O: lipids"),
    (2845, 2860, "CH₂ symmetric stretch: lipids"),
    (2915, 2935, "CH₂ asymmetric stretch: lipids"),
    (2950, 2965, "CH₃ asymmetric stretch: proteins, lipids"),
    (3270, 3310, "amide A: N–H stretch"),
]


def band_name(wn: float) -> str:
    for lo, hi, name in BANDS:
        if lo <= wn <= hi:
            return name
    return ""


def block_ids(flat_idx: np.ndarray, W: int, block: int = 16) -> np.ndarray:
    r, c = np.divmod(flat_idx, W)
    return (r // block) * 100000 + (c // block)


def compare(X: np.ndarray, wn: np.ndarray, sel: np.ndarray, blocks: np.ndarray,
            n_boot: int = 300, seed: int = 0) -> dict:
    """A (sel==1) minus B (sel==2): mean difference, block-bootstrap 95% CI,
    Cohen's d per channel and the top separating bands."""
    rng = np.random.default_rng(seed)
    out = {"wn": wn.tolist()}
    groups = {}
    for g in (1, 2):
        m = sel == g
        if m.sum() < 2:
            raise ValueError("both groups need at least 2 pixels")
        ub, inv = np.unique(blocks[m], return_inverse=True)
        sums = np.zeros((len(ub), X.shape[1]))
        np.add.at(sums, inv, X[m])
        counts = np.bincount(inv, minlength=len(ub)).astype(float)
        groups[g] = (sums, counts, X[m])
    mA, mB = groups[1][2].mean(0), groups[2][2].mean(0)
    diff = mA - mB
    boots = np.empty((n_boot, X.shape[1]))
    for b in range(n_boot):
        means = []
        for g in (1, 2):
            sums, counts, _ = groups[g]
            k = rng.integers(0, len(counts), len(counts))
            means.append(sums[k].sum(0) / counts[k].sum())
        boots[b] = means[0] - means[1]
    lo, hi = np.percentile(boots, [2.5, 97.5], axis=0)
    sA, sB = groups[1][2].std(0), groups[2][2].std(0)
    d = diff / (np.sqrt((sA**2 + sB**2) / 2) + 1e-12)
    sig = (lo > 0) | (hi < 0)
    # top bands: local maxima of |d| among channels whose CI excludes 0
    ad = np.abs(d) * sig
    peaks = [i for i in range(1, len(ad) - 1) if ad[i] > 0 and ad[i] >= ad[i - 1] and ad[i] >= ad[i + 1]]
    peaks = sorted(peaks, key=lambda i: -ad[i])
    top, used = [], []
    nb = min(len(groups[1][1]), len(groups[2][1]))
    if nb < 5:            # too few independent blocks for the bootstrap to mean anything
        peaks = []
    for i in peaks:
        if all(abs(wn[i] - wn[j]) > 25 for j in used):
            used.append(i)
            top.append({"wn": float(wn[i]), "d": float(d[i]), "diff": float(diff[i]),
                        "higher_in": "A" if diff[i] > 0 else "B", "band": band_name(float(wn[i]))})
        if len(top) == 6:
            break
    out.update(diff=diff.tolist(), lo=lo.tolist(), hi=hi.tolist(), d=d.tolist(),
               meanA=mA.tolist(), meanB=mB.tolist(), top=top,
               n_blocks=[int(len(groups[1][1])), int(len(groups[2][1]))],
               n_px=[int((sel == 1).sum()), int((sel == 2).sum())],
               unit="16 px spatial blocks (block bootstrap, 95% CI)",
               too_few_blocks=bool(nb < 5))
    return out


EDGE_BINS = np.array([0, 1.5, 2.5, 3.5, 5, 7, 10, 15, 25, 1e9])


def match_on(values: np.ndarray, sel: np.ndarray, bins=EDGE_BINS, seed: int = 0) -> np.ndarray:
    """Subsample A and B so their distributions of `values` (e.g. distance to
    edge) match bin by bin. Returns a new selection."""
    rng = np.random.default_rng(seed)
    out = np.zeros_like(sel)
    b = np.digitize(values, bins)
    for k in np.unique(b):
        ia = np.flatnonzero((sel == 1) & (b == k))
        ib = np.flatnonzero((sel == 2) & (b == k))
        n = min(len(ia), len(ib))
        if n:
            out[rng.choice(ia, n, replace=False)] = 1
            out[rng.choice(ib, n, replace=False)] = 2
    return out


def ks_p(a: np.ndarray, b: np.ndarray) -> float:
    from scipy.stats import ks_2samp
    if len(a) < 2 or len(b) < 2:
        return float("nan")
    return float(ks_2samp(a, b).pvalue)


def fisher_ratio(X: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Between-group over within-group variance, per channel."""
    classes = np.unique(y)
    mu = X.mean(0)
    between = np.zeros(X.shape[1])
    within = np.zeros(X.shape[1])
    for c in classes:
        Xc = X[y == c]
        between += len(Xc) * (Xc.mean(0) - mu) ** 2
        within += ((Xc - Xc.mean(0)) ** 2).sum(0)
    return between / (len(classes) - 1 + 1e-12) / (within / max(len(X) - len(classes), 1) + 1e-12)
