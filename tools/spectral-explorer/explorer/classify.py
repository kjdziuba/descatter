"""A deliberately simple, fast classifier for diagnostics (PCA -> LDA).

It is not your model. It exists so that preprocessing A/B comparisons and
scatter-vs-confidence plots have *some* class probabilities to look at when no
external model output is loaded. Splits are by group (core/slide) whenever more
than one labelled group exists; a single cube falls back to a spatial block split
and says so, because pixel-level splits leak.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from sklearn.decomposition import PCA
from sklearn.discriminant_analysis import LinearDiscriminantAnalysis
from sklearn.metrics import f1_score
from sklearn.pipeline import make_pipeline


@dataclass
class Fitted:
    model: object
    classes: np.ndarray
    maha_mean: np.ndarray
    maha_icov: np.ndarray
    maha_scale: float
    split: str
    val_macro_f1: float | None
    n_train: int
    n_val: int
    val_f1_per_class: dict | None = None
    unseen_classes: list | None = None


def block_split(H: int, W: int, tissue_idx: np.ndarray, block: int = 32) -> np.ndarray:
    """True = train. Checkerboard of blocks; still spatially correlated at block edges."""
    r, c = np.divmod(tissue_idx, W)
    return ((r // block + c // block) % 2) == 0


def fit(X: np.ndarray, y: np.ndarray, train: np.ndarray, split: str, n_pc: int = 20) -> Fitted:
    lab = y >= 0
    tr, va = lab & train, lab & ~train
    classes = np.unique(y[tr])
    if len(classes) < 2:
        raise ValueError("need at least two labelled classes in the training pixels")
    n_pc = int(min(n_pc, X.shape[1], tr.sum() - 1))
    model = make_pipeline(PCA(n_pc, random_state=0), LinearDiscriminantAnalysis())
    model.fit(X[tr], y[tr])
    f1, per, unseen = None, None, None
    if va.sum() > 0:
        present = np.unique(y[va])
        pred = model.predict(X[va])
        f1 = float(f1_score(y[va], pred, labels=present, average="macro", zero_division=0))
        per = {int(k): float(v) for k, v in zip(present, f1_score(y[va], pred, labels=present, average=None, zero_division=0))}
        unseen = [int(k) for k in present if k not in classes]
    Z = model[0].transform(X[tr])
    mu = Z.mean(0)
    icov = np.linalg.pinv(np.cov(Z, rowvar=False))
    d = _maha(Z, mu, icov)
    return Fitted(model, classes, mu, icov, float(np.percentile(d, 95)) or 1.0,
                  split, f1, int(tr.sum()), int(va.sum()), per, unseen)


def _maha(Z, mu, icov):
    D = Z - mu
    return np.sqrt(np.einsum("ij,jk,ik->i", D, icov, D))


def predict(f: Fitted, X: np.ndarray) -> dict[str, np.ndarray]:
    P = f.model.predict_proba(X).astype(np.float32)
    Z = f.model[0].transform(X)
    return {
        "proba": P,
        "pred": f.classes[P.argmax(1)].astype(np.float32),
        # >1 means further from the training data than 95% of training pixels
        "ood": (_maha(Z, f.maha_mean, f.maha_icov) / f.maha_scale).astype(np.float32),
    }
