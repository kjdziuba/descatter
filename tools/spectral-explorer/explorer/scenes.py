"""Precompute the visual scenes, on the machine that holds the data.

    python -m explorer.scenes --data ~/Projects/explorer_data/pcuk2023_sample --out ~/.spectral-explorer/scenes/pcuk
    python -m explorer.scenes --synthetic --out /tmp/scenes/synth

The browser only plays back what is computed here, so every number on screen
comes from this file and can be checked. Four scenes:

  steps     the same pixels after each processing step, in 3D, with how much of
            the main variation follows tissue class, slide and distance to edge
  learning  a small autoencoder trained on some slides, watched as it learns a
            core from a slide it never saw
  cube      the measured cube as a 3D block, and what scatter correction removes
  pipelines every combination of processing choices, scored on unseen slides,
            next to the same run with the labels slid out of register

Leakage rules: classifiers are always scored on a slide they were not trained
on, and the scatter-correction reference is taken from training slides only.
"""
from __future__ import annotations

import argparse
import base64
import io
import itertools
import json
import os
import time
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage
from scipy.linalg import orthogonal_procrustes
from scipy.signal import hilbert

from . import synth
from .adapters import discover
from .cube import Cube
from .preprocess import Settings, channel_keep, run

WN_LO, WN_HI = 950.0, 1800.0
CLASS_SLOTS = 3          # categorical colours that stay distinguishable in a scatter plot
rng0 = np.random.default_rng(0)


# ---------------------------------------------------------------- helpers ---
def png(img: np.ndarray) -> str:
    buf = io.BytesIO()
    Image.fromarray(np.ascontiguousarray(img)).save(buf, format="PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def rl(a, n=3):
    return np.round(np.asarray(a, dtype=np.float64), n).tolist()


def hex2rgb(h):
    return [int(h[i:i + 2], 16) for i in (1, 3, 5)]


# validated dark-surface categorical slots (dataviz reference palette, first three)
SLOT = ["#338ced", "#e76624", "#00a888"]
OTHER, UNLAB = "#8a8a8a", "#3a3a3a"
SEQ = ["#0e3d7e", "#0f4a96", "#1757ac", "#1b64be", "#2370cd", "#257de0", "#338ced",
       "#519ced", "#6aabf1", "#84b9f3", "#9dc8f7", "#b6d5f8", "#cce3fd"]


def seq_rgb(v: np.ndarray) -> np.ndarray:
    """v in [0,1] -> RGB uint8 on the single-hue sequential ramp (dark -> light)."""
    lut = np.array([hex2rgb(h) for h in SEQ], float)
    x = np.clip(v, 0, 1) * (len(lut) - 1)
    i = np.floor(x).astype(int).clip(0, len(lut) - 2)
    f = (x - i)[..., None]
    return (lut[i] * (1 - f) + lut[i + 1] * f).astype(np.uint8)


def f1_macro(y, p, labels):
    if len(labels) == 0:
        return float("nan")
    out = []
    for c in labels:
        tp = np.sum((p == c) & (y == c))
        fp = np.sum((p == c) & (y != c))
        fn = np.sum((p != c) & (y == c))
        out.append(0.0 if tp == 0 else 2 * tp / (2 * tp + fp + fn))
    return float(np.mean(out))


def bal_acc(y, p):
    cls = np.unique(y)
    return float(np.mean([np.mean(p[y == c] == c) for c in cls]))


def pca_fit(X, k, max_n=20000, seed=0):
    r = np.random.default_rng(seed)
    idx = r.choice(len(X), min(max_n, len(X)), replace=False)
    Xf = X[idx].astype(np.float64)
    mu = Xf.mean(0)
    _, S, Vt = np.linalg.svd(Xf - mu, full_matrices=False)
    return mu, Vt[:k], S[:k] ** 2 / (S ** 2).sum()


class LDA:
    """Plain linear discriminant analysis with a shrunk pooled covariance."""

    def fit(self, Z, y):
        self.cls = np.unique(y)
        mus = np.stack([Z[y == c].mean(0) for c in self.cls])
        R = Z - mus[np.searchsorted(self.cls, y)]
        C = np.cov(R.T) + 1e-3 * np.eye(Z.shape[1]) * np.trace(np.cov(R.T)) / Z.shape[1]
        Ci = np.linalg.inv(C)
        pri = np.array([np.mean(y == c) for c in self.cls])
        self.W = mus @ Ci
        self.b = -0.5 * np.sum(self.W * mus, 1) + np.log(pri)
        return self

    def predict(self, Z):
        return self.cls[np.argmax(Z @ self.W.T + self.b, 1)]


class Logistic:
    """Multinomial logistic regression, full-batch gradient descent with L2."""

    def fit(self, Z, y, iters=300, lr=0.5, l2=1e-3):
        self.cls = np.unique(y)
        self.mu, self.sd = Z.mean(0), Z.std(0) + 1e-9
        X = (Z - self.mu) / self.sd
        Y = (y[:, None] == self.cls[None]).astype(float)
        W = np.zeros((X.shape[1], len(self.cls)))
        b = np.zeros(len(self.cls))
        for _ in range(iters):
            L = X @ W + b
            L -= L.max(1, keepdims=True)
            P = np.exp(L)
            P /= P.sum(1, keepdims=True)
            G = (P - Y) / len(X)
            W -= lr * (X.T @ G + l2 * W)
            b -= lr * G.sum(0)
        self.W, self.b = W, b
        return self

    def predict(self, Z):
        return self.cls[np.argmax(((Z - self.mu) / self.sd) @ self.W + self.b, 1)]


# ------------------------------------------------------------------- data ---
class Data:
    """All tissue pixels of all cubes, cropped to 950-1800 cm-1."""

    def __init__(self, cubes: list[Cube]):
        self.cubes = cubes
        wn0 = cubes[0].wn[(cubes[0].wn >= WN_LO - 10) & (cubes[0].wn <= WN_HI + 10)]
        keep = (wn0 >= WN_LO - 1) & (wn0 <= WN_HI + 1)
        self.wn = wn0[keep]
        self.cut = [c for c in (cubes[0].default_cut or []) if c[1] > WN_LO and c[0] < WN_HI]
        Xs, cube_of, flat, edge = [], [], [], []
        for i, c in enumerate(cubes):
            ck = (c.wn >= WN_LO - 10) & (c.wn <= WN_HI + 10)      # keep memory down: drop the high-wavenumber end
            c.spectra, c.wn = np.ascontiguousarray(c.spectra[..., ck]), c.wn[ck]
            S = c.tissue_spectra()
            if len(c.wn) != len(wn0) or not np.allclose(c.wn, wn0):
                S = np.stack([np.interp(self.wn, c.wn, s) for s in S])
            else:
                S = S[:, keep]
            Xs.append(S.astype(np.float32))
            cube_of.append(np.full(len(S), i, np.int32))
            flat.append(c.tissue_idx)
            d = ndimage.distance_transform_edt(c.mask).ravel()[c.tissue_idx]
            edge.append(d.astype(np.float32))
        self.X = np.concatenate(Xs)
        self.cube_of = np.concatenate(cube_of)
        self.flat = np.concatenate(flat)
        self.edge = np.concatenate(edge)
        self.slides = list(dict.fromkeys(c.group for c in cubes))
        self.slide_of = np.array([self.slides.index(cubes[i].group) for i in self.cube_of])
        W = np.array([c.mask.shape[1] for c in cubes])
        self.y_, self.x_ = self.flat // W[self.cube_of], self.flat % W[self.cube_of]
        self.block = self.cube_of * 1_000_000 + (self.y_ // 32) * 1000 + self.x_ // 32
        # one class list across cubes, ordered by how many labelled pixels each has
        names, lab = [], []
        for c in cubes:
            l = np.full(len(c.tissue_idx), -1, np.int64)
            if c.labels is not None:
                raw = c.labels.ravel()[c.tissue_idx]
                for j, n in enumerate(c.label_names):
                    if np.any(raw == j):
                        if n not in names:
                            names.append(n)
                        l[raw == j] = names.index(n)
            lab.append(l)
        lab = np.concatenate(lab)
        counts = np.array([np.sum(lab == k) for k in range(len(names))])
        order = np.argsort(-counts, kind="stable")
        remap = np.full(len(names) + 1, -1)
        remap[order] = np.arange(len(names))
        self.y = np.where(lab >= 0, remap[lab], -1)
        self.class_names = [names[k] for k in order]
        self.class_counts = counts[order].tolist()
        self.colour = [SLOT[k] if k < CLASS_SLOTS else OTHER for k in range(len(names))]
        self.refsub = np.random.default_rng(1).choice(len(self.X), min(20000, len(self.X)), replace=False)

    def settings(self, **kw) -> Settings:
        s = Settings(wn_min=WN_LO, wn_max=WN_HI, cut=None, emsc=False, emsc_dispersive=False)
        for k, v in kw.items():
            setattr(s, k, v)
        return s

    def process(self, s: Settings, rows=None, ref_rows=None):
        X = self.X if rows is None else self.X[rows]
        ref = None
        if s.emsc:
            keep = channel_keep(self.wn, s, self.cut)
            rr = self.refsub if ref_rows is None else ref_rows
            ref = np.median(self.X[rr][:, keep], 0)
        return run(X, self.wn, s, self.cut, ref_override=ref)

    def class_rgb(self, k):
        return hex2rgb(self.colour[k]) if k >= 0 else hex2rgb(UNLAB)

    def label_image(self, ci: int, y: np.ndarray, alpha=None) -> np.ndarray:
        """RGBA image of one cube from per-tissue-pixel class ids (cube rows only)."""
        c = self.cubes[ci]
        H, W = c.mask.shape
        img = np.zeros((H * W, 4), np.uint8)
        lut = np.array([self.class_rgb(k) for k in range(len(self.class_names))] + [hex2rgb(UNLAB)], np.uint8)
        img[c.tissue_idx, :3] = lut[np.where(y >= 0, y, len(self.class_names))]
        img[c.tissue_idx, 3] = 255 if alpha is None else alpha
        return img.reshape(H, W, 4)


def synthetic_cubes() -> list[Cube]:
    """Four synthetic cores on three slides, each slide with its own gain,
    baseline tilt and a 1 cm-1 wavenumber offset: a known slide effect."""
    out = []
    for seed, slide in [(0, "slide A"), (1, "slide B"), (2, "slide C"), (3, "slide C")]:
        c = synth.make(seed=seed, group=slide)
        k = "ABC".index(slide[-1])
        gain = [1.0, 1.18, 0.86][k]
        tilt = [0.0, 0.06, -0.04][k]
        shift = [0.0, 1.0, -1.0][k]
        x = (c.wn - c.wn.mean()) / np.ptp(c.wn)
        S = np.stack([np.interp(c.wn, c.wn + shift, s) for s in c.spectra.reshape(-1, len(c.wn))])
        S = S.reshape(c.spectra.shape) * gain + tilt * x
        c.spectra = S.astype(np.float32)
        c.id = f"synth:{slide.replace(' ', '')}_{seed}"
        out.append(c)
    return out


# ------------------------------------------------------- scene 1: steps ---
STEPS = [
    ("Measured", "Absorbance as recorded, 950 to 1800 cm⁻¹.", {"cut": []}),
    ("Wax bands removed", "1340 to 1490 cm⁻¹ dropped, because the paraffin wax absorbs there.", {"cut": None}),
    ("Scatter corrected", "Each spectrum fitted as: average tissue spectrum × thickness + smooth baseline + "
     "scatter-shaped distortion. The baseline and distortion are subtracted and the thickness divided out.",
     {"cut": None, "emsc": True, "emsc_poly": 2, "emsc_dispersive": True}),
    ("Second derivative", "Savitzky–Golay second derivative over 9 points, then scaled to unit length. "
     "Sharpens overlapping bands and removes what is left of the baseline.",
     {"cut": None, "emsc": True, "emsc_poly": 2, "emsc_dispersive": True, "sg_window": 9, "sg_deriv": 2, "norm": "vector"}),
]


def eta2(Z, groups, w):
    """Share of the variance of the scores Z (weighted per column) explained by group means."""
    tot, between = 0.0, 0.0
    for j in range(Z.shape[1]):
        z = Z[:, j]
        m = z.mean()
        tot += w[j] * np.sum((z - m) ** 2)
        for g in np.unique(groups):
            sel = groups == g
            between += w[j] * sel.sum() * (z[sel].mean() - m) ** 2
    return float(between / (tot + 1e-12))


def edge_bins(d):
    return np.digitize(d, [1.5, 2.5, 3.5, 5.5, 8.5])


def class_on_unseen_slide(D: Data, X: np.ndarray, rows: np.ndarray, k=10, model="lda", ref=None):
    """Mean macro-F1 over held-out slides (train on the others). X is processed rows."""
    res = []
    for s in range(len(D.slides)):
        tr = (D.slide_of[rows] != s) & (D.y[rows] >= 0)
        te = (D.slide_of[rows] == s) & (D.y[rows] >= 0)
        if tr.sum() < 50 or te.sum() < 20:
            continue
        itr = np.flatnonzero(tr)
        if len(itr) > 20000:
            itr = np.random.default_rng(s).choice(itr, 20000, replace=False)
        mu, V, _ = pca_fit(X[itr], k)
        Ztr, Zte = (X[itr] - mu) @ V.T, (X[te] - mu) @ V.T
        m = (LDA() if model == "lda" else Logistic()).fit(Ztr, D.y[rows][itr])
        p = m.predict(Zte)
        yt = D.y[rows][te]
        labs = sorted(set(np.unique(yt)) & set(m.cls))
        res.append(f1_macro(yt, p, labs))
    return res


def slide_identity(D: Data, X, rows, k=10):
    if len(D.slides) < 2:
        return None
    blocks = D.block[rows]
    ub = np.unique(blocks)
    fold = np.random.default_rng(0).permutation(len(ub)) % 5
    fb = fold[np.searchsorted(ub, blocks)]
    ys, ps = [], []
    for f in range(5):
        tr, te = np.flatnonzero(fb != f), np.flatnonzero(fb == f)
        if len(tr) > 20000:
            tr = np.random.default_rng(f).choice(tr, 20000, replace=False)
        mu, V, _ = pca_fit(X[tr], k)
        m = LDA().fit((X[tr] - mu) @ V.T, D.slide_of[rows][tr])
        ys.append(D.slide_of[rows][te])
        ps.append(m.predict((X[te] - mu) @ V.T))
    return bal_acc(np.concatenate(ys), np.concatenate(ps))


def scene_steps(D: Data, out: Path, n_points=5000):
    r = np.random.default_rng(0)
    lab = np.flatnonzero(D.y >= 0)
    unl = np.flatnonzero(D.y < 0)
    n_lab = min(len(lab), n_points // 2 if len(unl) else n_points)
    sample = np.concatenate([r.choice(lab, n_lab, replace=False) if len(lab) else [],
                             r.choice(unl, min(len(unl), n_points - n_lab), replace=False) if len(unl) else []]).astype(int)
    sample.sort()
    # metric subsample: all labelled up to 60k + random tissue up to 60k
    msub = np.unique(np.concatenate([r.choice(lab, min(60000, len(lab)), replace=False) if len(lab) else [],
                                     r.choice(len(D.X), min(60000, len(D.X)), replace=False)]).astype(int))
    steps, prev, bin_parts, offset = [], None, [], 0
    scatter_map = D.process(D.settings(emsc=True, emsc_poly=2, emsc_dispersive=True)).coef["emsc_dispersive_rel"]
    for name, how, kw in STEPS:
        s = D.settings(**kw)
        t0 = time.time()
        res = D.process(s, rows=np.union1d(sample, msub))
        allrows = np.union1d(sample, msub)
        X = res.X
        pos = np.searchsorted(allrows, sample)
        Xs = X[pos]
        mu, V, ev = pca_fit(Xs, 3)
        Z = (Xs - mu) @ V.T
        Z /= np.sqrt((Z ** 2).sum(1).mean()) + 1e-12
        if prev is not None:
            R, _ = orthogonal_procrustes(Z, prev)
            Z = Z @ R
        prev = Z
        # what drives the three main directions (weighted by their variance)
        wax = np.zeros(len(res.wn), bool)
        for lo_, hi_ in D.cut:
            wax |= (res.wn >= lo_) & (res.wn <= hi_)
        var = Xs.var(0)
        wax_share = float(var[wax].sum() / (var.sum() + 1e-12)) if wax.any() else None
        lab_s = D.y[sample] >= 0
        drivers = {
            "class": eta2(Z[lab_s], D.y[sample][lab_s], ev) if lab_s.sum() > 10 else None,
            "slide": eta2(Z, D.slide_of[sample], ev) if len(D.slides) > 1 else None,
            "edge": eta2(Z, edge_bins(D.edge[sample]), ev),
        }
        cls = class_on_unseen_slide(D, X, allrows)
        sid = slide_identity(D, X, allrows)
        # spectra of the sample pixels, every 2nd channel, int16
        step2 = slice(None, None, 2)
        Q = Xs[:, step2]
        scale = float(np.abs(Q).max() / 32000 + 1e-12)
        q = np.round(Q / scale).astype(np.int16)
        bin_parts.append(q.tobytes())
        # class median and 10-90% band on the full channel grid
        bands = []
        for k in range(min(len(D.class_names), CLASS_SLOTS + 1)):
            if k < CLASS_SLOTS:
                sel = D.y[allrows] == k
                label = D.class_names[k]
            else:
                sel = D.y[allrows] >= CLASS_SLOTS
                label = "Other classes"
            if sel.sum() < 10:
                continue
            P = np.percentile(X[sel], [10, 50, 90], axis=0)
            bands.append({"name": label, "colour": D.colour[k] if k < CLASS_SLOTS else OTHER,
                          "p10": rl(P[0], 5), "p50": rl(P[1], 5), "p90": rl(P[2], 5)})
        steps.append({
            "name": name, "how": how, "pos": rl(Z, 3), "explained": rl(ev, 3),
            "drivers": drivers, "class_f1_unseen_slide": rl(cls, 3), "slide_identity": sid,
            "wn": rl(res.wn, 2), "spectra": {"offset": offset, "n": len(sample), "b": int(q.shape[1]),
                                              "scale": scale, "wn": rl(res.wn[step2], 2)},
            "bands": bands, "seconds": round(time.time() - t0, 1), "wax_variance_share": wax_share,
        })
        offset += len(q.tobytes())
        print(f"  step {name}: F1 unseen slide {np.round(cls, 3)}, slide id {sid}, drivers {drivers}")
    (out / "steps.bin").write_bytes(b"".join(bin_parts))
    # per-cube maps for linking
    cubes = []
    for i, c in enumerate(D.cubes):
        rows = np.flatnonzero(D.cube_of == i)
        H, W = c.mask.shape
        am = D.X[rows][:, (D.wn >= 1600) & (D.wn <= 1700)].max(1)
        lo, hi = np.percentile(am, [1, 99])
        g = np.zeros(H * W, np.uint8)
        g[c.tissue_idx] = (40 + 160 * np.clip((am - lo) / (hi - lo + 1e-9), 0, 1)).astype(np.uint8)
        sc = scatter_map[rows] if scatter_map is not None else np.zeros(len(rows))
        cubes.append({
            "id": c.id, "slide": c.group, "H": H, "W": W, "flat": c.tissue_idx.tolist(),
            "label": D.y[rows].tolist(), "edge": np.minimum(D.edge[rows], 255).astype(int).tolist(),
            "scatter": rl(sc, 4), "amide": png(g.reshape(H, W)),
            "he": png(c.rgb) if c.rgb is not None else None,
        })
    sc_all = scatter_map if scatter_map is not None else np.zeros(len(D.X))
    return {"steps": steps, "points": {
        "cube": D.cube_of[sample].tolist(), "flat": D.flat[sample].tolist(),
        "label": D.y[sample].tolist(), "slide": D.slide_of[sample].tolist(),
        "edge": np.minimum(D.edge[sample], 255).astype(int).tolist(),
        "scatter": rl(sc_all[sample], 4)}, "cubes": cubes}


# ---------------------------------------------------- scene 2: learning ---
class AE:
    """Autoencoder with a 3-number bottleneck and a class head on the bottleneck."""

    def __init__(self, D, K, H=64, Z=3, seed=0):
        r = np.random.default_rng(seed)
        g = lambda a, b: r.standard_normal((a, b)) * np.sqrt(1.0 / a)
        self.p = {"W1": g(D, H), "b1": np.zeros(H), "W2": g(H, Z), "b2": np.zeros(Z),
                  "W3": g(Z, H), "b3": np.zeros(H), "W4": g(H, D), "b4": np.zeros(D),
                  "Wc": g(Z, K) * 0.1, "bc": np.zeros(K)}
        self.m = {k: np.zeros_like(v) for k, v in self.p.items()}
        self.v = {k: np.zeros_like(v) for k, v in self.p.items()}
        self.t = 0

    def forward(self, X):
        p = self.p
        h1 = np.tanh(X @ p["W1"] + p["b1"])
        z = h1 @ p["W2"] + p["b2"]
        h2 = np.tanh(z @ p["W3"] + p["b3"])
        Xr = h2 @ p["W4"] + p["b4"]
        L = z @ p["Wc"] + p["bc"]
        return h1, z, h2, Xr, L

    def step(self, X, y, lam=0.3, lr=2e-3):
        p = self.p
        h1, z, h2, Xr, L = self.forward(X)
        n, D = X.shape
        dXr = 2 * (Xr - X) / (n * D)
        lab = y >= 0
        dL = np.zeros_like(L)
        if lab.any():
            P = np.exp(L - L.max(1, keepdims=True))
            P /= P.sum(1, keepdims=True)
            Y = np.zeros_like(P)
            Y[np.flatnonzero(lab), y[lab]] = 1
            dL[lab] = lam * (P[lab] - Y[lab]) / lab.sum()
        g = {"W4": h2.T @ dXr, "b4": dXr.sum(0)}
        dh2 = dXr @ p["W4"].T
        da3 = dh2 * (1 - h2 ** 2)
        g["W3"], g["b3"] = z.T @ da3, da3.sum(0)
        g["Wc"], g["bc"] = z.T @ dL, dL.sum(0)
        dz = da3 @ p["W3"].T + dL @ p["Wc"].T
        g["W2"], g["b2"] = h1.T @ dz, dz.sum(0)
        da1 = (dz @ p["W2"].T) * (1 - h1 ** 2)
        g["W1"], g["b1"] = X.T @ da1, da1.sum(0)
        self.t += 1
        for k in p:
            self.m[k] = 0.9 * self.m[k] + 0.1 * g[k]
            self.v[k] = 0.999 * self.v[k] + 0.001 * g[k] ** 2
            mh = self.m[k] / (1 - 0.9 ** self.t)
            vh = self.v[k] / (1 - 0.999 ** self.t)
            p[k] -= lr * mh / (np.sqrt(vh) + 1e-8)


def pick_heldout(D: Data, name: str | None):
    if name:
        for i, c in enumerate(D.cubes):
            if name in c.id:
                return i
    best, bi = -1, 0
    for i, c in enumerate(D.cubes):
        n = np.sum((D.cube_of == i) & (D.y >= 0))
        if n > best:
            best, bi = n, i
    return bi


def scene_learning(D: Data, out: Path, heldout: int, steps_total=3000, n_frames=36):
    s = D.settings(emsc=True, emsc_poly=2, emsc_dispersive=True)
    train_rows = np.flatnonzero(D.slide_of != D.slide_of[np.flatnonzero(D.cube_of == heldout)[0]])
    ref_rows = train_rows[np.random.default_rng(2).choice(len(train_rows), min(20000, len(train_rows)), replace=False)]
    res = D.process(s, ref_rows=ref_rows)
    X = res.X[:, ::2]
    wn = res.wn[::2]
    mu = X[train_rows].mean(0)
    sd = np.full(X.shape[1], float(X[train_rows].std()) + 1e-6)      # one scale for all channels: noisy channels don't count extra
    Xn = ((X - mu) / sd).astype(np.float64)
    K = max(1, len(D.class_names))
    r = np.random.default_rng(3)
    tr = r.choice(train_rows, min(30000, len(train_rows)), replace=False)
    ho = np.flatnonzero(D.cube_of == heldout)
    model = AE(Xn.shape[1], K)
    frames_at = sorted(set(np.unique(np.round(np.geomspace(1, steps_total, n_frames - 1)).astype(int)).tolist() + [0]))
    # points to follow in the latent space
    s_tr = r.choice(tr, min(2000, len(tr)), replace=False)
    s_ho = r.choice(ho, min(2000, len(ho)), replace=False)
    pts = np.concatenate([s_tr, s_ho])
    c = D.cubes[heldout]
    H, W = c.mask.shape
    # display bands for the false-colour image: Amide I, Amide II, ~1240
    bands = [int(np.argmin(np.abs(wn - v))) for v in (1655, 1545, 1240)]
    meas = X[ho][:, bands]
    lo, hi = np.percentile(meas, 1, axis=0), np.percentile(meas, 99, axis=0)

    def rgb_img(V):
        img = np.zeros((H * W, 4), np.uint8)
        img[c.tissue_idx, :3] = (255 * np.clip((V - lo) / (hi - lo + 1e-9), 0, 1)).astype(np.uint8)
        img[c.tissue_idx, 3] = 255
        return img.reshape(H, W, 4)

    # probe pixels: interior and edge pixel of the two biggest classes, plus two unlabelled
    probes = []
    yh, eh = D.y[ho], D.edge[ho]
    for k in range(min(2, K)):
        for edge in (False, True):
            cand = np.flatnonzero((yh == k) & ((eh <= 1.5) if edge else (eh >= np.percentile(eh, 75))))
            if len(cand):
                j = int(cand[r.integers(len(cand))])
                probes.append({"row": j, "what": f"{D.class_names[k]}, {'at the tissue edge' if edge else 'deep inside the tissue'}"})
    for j in r.choice(len(ho), 2, replace=False):
        probes.append({"row": int(j), "what": "unlabelled pixel"})
    for p in probes:
        p["flat"] = int(c.tissue_idx[p["row"]])
        p["measured"] = rl(X[ho][p["row"]], 5)

    frames, bin_parts, off = [], [], 0
    order = r.permutation(len(tr))
    bs, ptr = 256, 0
    for t in range(steps_total + 1):
        if t in frames_at:
            _, zp, _, _, _ = model.forward(Xn[pts])
            _, zh, _, Xrh, Lh = model.forward(Xn[ho])
            rec = Xrh * sd + mu
            err = np.sqrt(((Xrh - Xn[ho]) ** 2).mean(1))
            ho_var = ((Xn[ho] - Xn[ho].mean(0)) ** 2).sum()
            tr5 = Xn[tr[:5000]]
            unexpl_unseen = float(((Xrh - Xn[ho]) ** 2).sum() / ho_var)
            _, _, _, Xrt, Lt = model.forward(Xn[tr[:5000]])
            err_tr = float(((Xrt - tr5) ** 2).sum() / ((tr5 - tr5.mean(0)) ** 2).sum())
            pred = Lh.argmax(1)
            P = np.exp(Lh - Lh.max(1, keepdims=True))
            P /= P.sum(1, keepdims=True)
            conf = P.max(1)
            labs = sorted(set(np.unique(yh[yh >= 0])) & set(np.unique(D.y[tr][D.y[tr] >= 0])))
            f1 = f1_macro(yh[yh >= 0], pred[yh >= 0], labs) if len(labs) else None
            ytr = D.y[tr[:5000]]
            f1t = f1_macro(ytr[ytr >= 0], Lt.argmax(1)[ytr >= 0], sorted(np.unique(ytr[ytr >= 0])))
            if t == 0:
                e_scale = float(np.percentile(err, 99)) + 1e-9
            e_img = np.zeros((H * W, 4), np.uint8)
            e_img[c.tissue_idx, :3] = seq_rgb(err / e_scale)
            e_img[c.tissue_idx, 3] = 255
            frames.append({
                "step": t, "epoch": round(t * bs / len(tr), 2),
                "z": rl(zp, 3), "recon_rgb": png(rgb_img(rec[:, bands])),
                "pred": png(D.label_image(heldout, pred, (80 + 175 * (conf - conf.min()) / (1 - conf.min() + 1e-9)).astype(np.uint8))),
                "err": png(e_img.reshape(H, W, 4)),
                "loss_train": round(err_tr, 4), "loss_unseen": round(unexpl_unseen, 4),
                "f1_unseen": None if f1 is None else round(f1, 3), "f1_train": round(f1t, 3),
                "probes": [rl(rec[p["row"]], 5) for p in probes],
            })
            print(f"  learning step {t}: variation not captured, train {err_tr:.3f} unseen {unexpl_unseen:.3f}; F1 unseen {f1}")
        if t == steps_total:
            break
        if ptr + bs > len(order):
            order, ptr = r.permutation(len(tr)), 0
        b = tr[order[ptr:ptr + bs]]
        ptr += bs
        model.step(Xn[b], D.y[b])
    return {
        "heldout": c.id, "heldout_slide": c.group, "H": H, "W": W,
        "trained_on": sorted({D.cubes[i].id for i in np.unique(D.cube_of[train_rows])}),
        "n_train_pixels": int(len(tr)), "steps_total": steps_total, "batch": bs,
        "wn": rl(wn, 2), "bands": [1655, 1545, 1240],
        "measured_rgb": png(rgb_img(meas)), "truth": png(D.label_image(heldout, yh)),
        "he": png(c.rgb) if c.rgb is not None else None,
        "points": {"label": D.y[pts].tolist(), "unseen": [0] * len(s_tr) + [1] * len(s_ho),
                   "flat": D.flat[pts].tolist(), "cube": D.cube_of[pts].tolist()},
        "probes": probes, "frames": frames,
        "architecture": f"{Xn.shape[1]} channels → 64 → 3 → 64 → {Xn.shape[1]}, class head on the 3 numbers",
    }


# --------------------------------------------------------- scene 3: cube ---
def scene_cube(D: Data, out: Path, ci: int, max_side=128, n_bands=192):
    c = D.cubes[ci]
    keep = (c.wn >= WN_LO) & (c.wn <= WN_HI)
    wn = c.wn[keep]
    A = c.spectra[..., keep].astype(np.float32)
    H, W, _ = A.shape
    f = int(np.ceil(max(H, W) / max_side))
    H2, W2 = H // f, W // f
    A = A[:H2 * f, :W2 * f].reshape(H2, f, W2, f, -1).mean((1, 3))
    mask = c.mask[:H2 * f, :W2 * f].reshape(H2, f, W2, f).mean((1, 3)) > 0.5
    edges = np.linspace(wn[0], wn[-1], n_bands + 1)
    idx = np.clip(np.digitize(wn, edges) - 1, 0, n_bands - 1)
    cnt = np.bincount(idx, minlength=n_bands)
    good = cnt > 0
    Ab = np.stack([A[..., idx == b].mean(-1) for b in np.flatnonzero(good)], -1)
    wb = np.array([wn[idx == b].mean() for b in np.flatnonzero(good)])
    nb = len(wb)
    flatA = Ab.reshape(-1, nb).astype(np.float64)
    tis = mask.ravel()
    # scatter model fitted on the channels outside the wax region, applied everywhere
    fit = np.ones(nb, bool)
    for lo, hi in D.cut:
        fit &= ~((wb >= lo) & (wb <= hi))
    ref = np.median(flatA[tis], 0)
    x = (wb - wb.mean()) / (np.ptp(wb) / 2)
    disp = np.imag(hilbert(ref - ref.mean()))
    cols = [np.ones_like(x), x, x ** 2]
    Mo = np.stack(cols + [ref], 1)
    disp = disp - Mo @ np.linalg.lstsq(Mo[fit], disp[fit], rcond=None)[0]
    disp /= np.linalg.norm(disp[fit]) + 1e-12
    M = np.stack(cols + [disp, ref], 1)
    C = flatA[:, fit] @ np.linalg.pinv(M[fit]).T
    b = C[:, -1]
    scat = C[:, 3:4] * disp[None]
    base = C[:, :3] @ M[:, :3].T
    chem = flatA - base - scat
    lo, hi = np.percentile(flatA[tis], [0.5, 99.5])
    q_meas = np.clip((flatA - lo) / (hi - lo) * 255, 0, 255)
    clo, chi = np.percentile(chem[tis], [0.5, 99.5])
    q_chem = np.where(tis[:, None], np.clip((chem - clo) / (chi - clo) * 255, 0, 255), 0)
    smax = np.percentile(np.abs(scat[tis]), 98) + 1e-12      # colour scale; the chart uses exact values
    q_scat = np.where(tis[:, None], np.clip(128 + 127 * scat / smax, 1, 255), 128)
    blobs = []
    for name, q in (("measured", q_meas), ("chemistry", q_chem), ("scatter", q_scat)):
        vol = q.reshape(H2, W2, nb).transpose(2, 0, 1).astype(np.uint8)   # (z, y, x)
        (out / f"cube_{name}.bin").write_bytes(np.ascontiguousarray(vol).tobytes())
        blobs.append(name)
    d_edge = ndimage.distance_transform_edt(mask)
    near = tis & (d_edge.ravel() <= 1.5)
    inner = tis & (d_edge.ravel() >= 4)
    rel = np.abs(C[:, 3]) / (np.abs(b) * np.linalg.norm(ref) + 1e-12)
    # where do the strongest values sit: edge, or inside the tissue (and on which annotated class)?
    strong = tis & (rel >= np.percentile(rel[tis], 95))
    Lfull = np.full(c.mask.size, -1)
    Lfull[c.tissue_idx] = D.y[D.cube_of == ci]
    Ld = Lfull.reshape(c.mask.shape)[f // 2::f, f // 2::f][:H2, :W2].ravel()
    s_in = strong & (d_edge.ravel() >= 4)
    lab_in = Ld[s_in & (Ld >= 0)]
    top_cls = None
    if len(lab_in):
        k = int(np.bincount(lab_in).argmax())
        base = float(np.mean(Ld[tis & (Ld >= 0)] == k))
        top_cls = {"name": D.class_names[k], "share": float(np.mean(lab_in == k)), "share_of_tissue": base}
    return {"id": c.id, "slide": c.group, "dims": [W2, H2, nb], "downsample": f, "wn": rl(wb, 2),
            "volumes": blobs, "ranges": {"measured": [float(lo), float(hi)], "chemistry": [float(clo), float(chi)],
                                         "scatter": [-float(smax), float(smax)]},
            "mask": png((mask * 255).astype(np.uint8)),
            "scatter_coef": rl(np.where(tis, C[:, 3], 0).reshape(H2, W2), 6), "scatter_basis": rl(disp, 6),
            "background_empty": float(np.mean(np.abs(flatA[~tis]).max(1) < 1e-6)) if (~tis).any() else 1.0,
            "scatter_edge_vs_inside": [float(np.median(rel[near])) if near.any() else None,
                                       float(np.median(rel[inner])) if inner.any() else None],
            "full_res": full_res_scatter_summary(D, ci),
            "strongest_5pct": {"inside_share": float(s_in.sum() / max(1, strong.sum())),
                               "edge_share": float((strong & (d_edge.ravel() <= 1.5)).sum() / max(1, strong.sum())),
                               "top_class_inside": top_cls},
            "wax_bands": [1462, 1373], "cut": D.cut}


def full_res_scatter_summary(D: Data, ci: int) -> dict:
    """At full resolution: edge vs inside ratio of the scatter-shaped term, and whether its
    strongest 5% sits on one annotated class far more than that class's share of tissue."""
    rows = np.flatnonzero(D.cube_of == ci)
    rel = np.abs(D.process(D.settings(emsc=True, emsc_poly=2, emsc_dispersive=True), rows=rows).coef["emsc_dispersive_rel"])
    e, y = D.edge[rows], D.y[rows]
    near, inner = e <= 1.5, e >= 4
    ratio = lambda keep: float(np.median(rel[near & keep]) / (np.median(rel[inner & keep]) + 1e-12)) if (near & keep).any() and (inner & keep).any() else None
    strong = rel >= np.percentile(rel, 95)
    out = {"edge_inside_ratio": ratio(np.ones(len(rel), bool)), "strong_near_edge": float(np.mean(near[strong])),
           "strong_inside": float(np.mean(inner[strong])), "hotspot": None}
    best = None
    for k in np.unique(y[y >= 0]):
        share, base = float(np.mean(y[strong] == k)), float(np.mean(y == k))
        if share >= 0.2 and share >= 3 * base and (best is None or share > best["share"]):
            best = {"name": D.class_names[k], "share": share, "share_of_tissue": base,
                    "class_in_top": float(np.mean(strong[y == k])), "edge_inside_ratio_without": ratio(y != k)}
    out["hotspot"] = best
    return out


# --------------------------------------------------- scene 4: pipelines ---
FACTORS = [
    ("wax", "Wax region", [("kept", {"cut": []}), ("removed", {"cut": None})]),
    ("scatter", "Scatter correction", [("none", {"emsc": False}),
                                       ("baseline only", {"emsc": True, "emsc_poly": 2, "emsc_dispersive": False}),
                                       ("baseline + edge distortion", {"emsc": True, "emsc_poly": 2, "emsc_dispersive": True})]),
    ("deriv", "Derivative", [("none", {}), ("first", {"sg_window": 9, "sg_deriv": 1}),
                             ("second", {"sg_window": 9, "sg_deriv": 2})]),
    ("scale", "Scaling", [("none", {"norm": "none"}), ("unit length", {"norm": "vector"}),
                          ("Amide I peak = 1", {"norm": "amide1"})]),
    ("model", "Classifier", [("linear discriminant", "lda"), ("logistic regression", "logreg")]),
]


def slid_labels(D: Data, rows, seed):
    """Labels slid across each training cube by a random offset: keeps the
    shapes and class proportions of the annotation, breaks its link to the
    spectra. The no-signal control."""
    r = np.random.default_rng(seed)
    y = np.full(len(rows), -1)
    for i, c in enumerate(D.cubes):
        sel = np.flatnonzero(D.cube_of[rows] == i)
        if not len(sel):
            continue
        H, W = c.mask.shape
        full = np.full(H * W, -1)
        full[c.tissue_idx] = D.y[D.cube_of == i]
        img = full.reshape(H, W)
        dy, dx = int(r.integers(H // 4, 3 * H // 4)), int(r.integers(W // 4, 3 * W // 4))
        img = np.roll(np.roll(img, dy, 0), dx, 1)
        y[sel] = img.ravel()[D.flat[rows][sel]]
    return y


def scene_pipelines(D: Data, out: Path, k=20):
    t0 = time.time()
    combos = list(itertools.product(*[range(len(f[2])) for f in FACTORS]))
    pre_keys = sorted({cb[:4] for cb in combos})
    slides = range(len(D.slides))
    lab_rows = np.flatnonzero(D.y >= 0)
    r = np.random.default_rng(5)
    results = {cb: {"real": {}, "slid": {}, "pred": {}} for cb in combos}
    for s in slides:
        tr_all = lab_rows[D.slide_of[lab_rows] != s]
        te = lab_rows[D.slide_of[lab_rows] == s]
        if len(tr_all) < 50 or len(te) < 20:
            continue
        tr = r.choice(tr_all, min(20000, len(tr_all)), replace=False)
        ref_pool = np.flatnonzero(D.slide_of != s)
        ref_rows = r.choice(ref_pool, min(20000, len(ref_pool)), replace=False)
        test_cubes = np.flatnonzero(np.array([D.slides.index(c.group) for c in D.cubes]) == s)
        te_all = np.flatnonzero(np.isin(D.cube_of, test_cubes))
        rows = np.unique(np.concatenate([tr, te_all]))
        y_slid = slid_labels(D, rows, seed=11 + s)
        for pk in pre_keys:
            kw = {}
            for fi, oi in enumerate(pk):
                kw |= FACTORS[fi][2][oi][1]
            if "cut" not in kw:
                kw["cut"] = None
            if kw.get("emsc") is False:
                kw["emsc_dispersive"] = False
            st = D.settings(**kw)
            X = D.process(st, rows=rows, ref_rows=ref_rows).X
            X = np.nan_to_num(X)
            itr = np.searchsorted(rows, tr)
            ite = np.searchsorted(rows, te)
            iall = np.searchsorted(rows, te_all)
            mu, V, _ = pca_fit(X[itr], k)
            Ztr, Zte, Zall = (X[itr] - mu) @ V.T, (X[ite] - mu) @ V.T, (X[iall] - mu) @ V.T
            ys = y_slid[itr]
            for mi, (_, mname) in enumerate(FACTORS[4][2]):
                cb = pk + (mi,)
                Model = LDA if mname == "lda" else Logistic
                m = Model().fit(Ztr, D.y[tr])
                p = m.predict(Zte)
                labs = sorted(set(np.unique(D.y[te])) & set(m.cls))
                results[cb]["real"][s] = f1_macro(D.y[te], p, labs)
                pall = m.predict(Zall)
                for ci in test_cubes:
                    results[cb]["pred"][int(ci)] = pall[D.cube_of[te_all] == ci]
                okm = ys >= 0
                m2 = Model().fit(Ztr[okm], ys[okm])
                p2 = m2.predict(Zte)
                labs2 = sorted(set(np.unique(D.y[te])) & set(m2.cls))
                results[cb]["slid"][s] = f1_macro(D.y[te], p2, labs2)
        print(f"  pipelines: held-out slide {D.slides[s]} done ({time.time() - t0:.0f}s)")
    rows_out = []
    for cb in combos:
        rr = results[cb]
        if not rr["real"]:
            continue
        rows_out.append({
            "options": list(cb),
            "per_slide": {D.slides[s]: round(v, 3) for s, v in rr["real"].items()},
            "mean": round(float(np.mean(list(rr["real"].values()))), 3),
            "slid_mean": round(float(np.mean(list(rr["slid"].values()))), 3),
            "steps": int(sum(o > 0 for o in cb[:4])),
            "maps": {D.cubes[ci].id: png(D.label_image(ci, p)) for ci, p in rr["pred"].items()},
        })
    # how far the score moves when only one choice changes
    by = {tuple(rw["options"]): rw for rw in rows_out}
    swings = []
    for fi, (key, label, opts) in enumerate(FACTORS):
        d_real, d_slid, per_opt = [], [], {o[0]: [] for o in opts}
        for cb, rw in by.items():
            per_opt[opts[cb[fi]][0]].append(rw["mean"])
            vals = [by[cb[:fi] + (o,) + cb[fi + 1:]] for o in range(len(opts)) if cb[:fi] + (o,) + cb[fi + 1:] in by]
            if len(vals) > 1 and cb[fi] == 0:
                d_real.append(max(v["mean"] for v in vals) - min(v["mean"] for v in vals))
                d_slid.append(max(v["slid_mean"] for v in vals) - min(v["slid_mean"] for v in vals))
        swings.append({"factor": key, "label": label, "median_swing": round(float(np.median(d_real)), 3),
                       "median_swing_slid": round(float(np.median(d_slid)), 3),
                       "mean_by_option": {o: round(float(np.mean(v)), 3) for o, v in per_opt.items() if v}})
    return {"factors": [{"key": f[0], "label": f[1], "options": [o[0] for o in f[2]]} for f in FACTORS],
            "pipelines": rows_out, "swings": swings, "slides": D.slides,
            "truth": {c.id: png(D.label_image(i, D.y[D.cube_of == i])) for i, c in enumerate(D.cubes)},
            "cube_slide": {c.id: c.group for c in D.cubes},
            "classes_scored": "classes present in both the training slides and the held-out slide",
            "seconds": round(time.time() - t0, 1)}


# -------------------------------------------------------------------- main ---
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", action="append", default=[])
    ap.add_argument("--synthetic", action="store_true")
    ap.add_argument("--out", required=True)
    ap.add_argument("--heldout", default=None, help="cube id (substring) to hold out in the learning scene")
    ap.add_argument("--volume", default=None, help="cube id (substring) for the 3D cube scene")
    ap.add_argument("--only", default="steps,learning,cube,pipelines")
    ap.add_argument("--learning-steps", type=int, default=3000)
    a = ap.parse_args()
    out = Path(a.out).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    if a.synthetic:
        cubes, title = synthetic_cubes(), "Synthetic demo data: 4 cores on 3 slides, known scatter at edges, known slide effect"
    else:
        reg = discover([Path(p).expanduser() for p in a.data])
        cubes = [loader() for cid, (label, loader) in sorted(reg.items()) if not cid.startswith("synth:")]
        title = f"{' + '.join(Path(p).expanduser().name for p in a.data)} \u00b7 {len(cubes)} cores"     # folder names only, never full paths
    D = Data(cubes)
    print(f"{len(cubes)} cubes, {len(D.X)} tissue pixels, {len(D.wn)} channels, slides {D.slides}, classes {D.class_names}")
    manifest = {"title": title, "created": time.strftime("%Y-%m-%d %H:%M"),
                "classes": [{"name": n, "colour": D.colour[i], "pixels": D.class_counts[i]} for i, n in enumerate(D.class_names)],
                "slides": D.slides, "cubes": [c.id for c in cubes], "n_pixels": int(len(D.X))}
    only = a.only.split(",")
    ho = pick_heldout(D, a.heldout)
    if "steps" in only:
        print("scene: processing steps")
        (out / "steps.json").write_text(json.dumps(scene_steps(D, out)))
    if "learning" in only:
        print("scene: model learning")
        (out / "learning.json").write_text(json.dumps(scene_learning(D, out, ho, steps_total=a.learning_steps)))
    if "cube" in only:
        print("scene: inside the cube")
        vi = pick_heldout(D, a.volume) if a.volume else 0
        (out / "cube.json").write_text(json.dumps(scene_cube(D, out, vi)))
    if "pipelines" in only:
        print("scene: all pipelines")
        (out / "pipelines.json").write_text(json.dumps(scene_pipelines(D, out)))
    old = json.loads((out / "manifest.json").read_text()) if (out / "manifest.json").exists() else {}
    (out / "manifest.json").write_text(json.dumps(old | manifest))
    print(f"wrote {out}")


if __name__ == "__main__":
    os.environ.setdefault("OMP_NUM_THREADS", "8")
    main()
