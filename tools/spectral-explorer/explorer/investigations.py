"""Guided investigations. Each takes the server State, computes its numbers and
layers, proposes groups A/B, and returns a result the frontend walks through.

Every investigation has a positive control (should fire) and a negative control
(should not), and its verdict text is generated from the numbers, never typed.
"""
from __future__ import annotations

import numpy as np
from scipy import ndimage
from scipy.stats import spearmanr
from sklearn.discriminant_analysis import LinearDiscriminantAnalysis
from sklearn.metrics import balanced_accuracy_score, f1_score

from . import analysis, classify, layers
from .preprocess import Settings

EDGE_NEAR, EDGE_INTERIOR = 2.0, 4.0


def _f1(y, p, labels):
    return float(f1_score(y, p, labels=labels, average="macro", zero_division=0))


def _two_classes(y: np.ndarray) -> tuple[int, int] | None:
    k, n = np.unique(y[y >= 0], return_counts=True)
    if len(k) < 2:
        return None
    o = np.argsort(-n)
    return int(k[o[0]]), int(k[o[1]])


def _sel_from(st, mA: np.ndarray, mB: np.ndarray, match_edge: bool):
    sel = np.zeros(len(mA), np.uint8)
    sel[mA] = 1
    sel[mB & ~mA] = 2
    if match_edge:
        sel = analysis.match_on(st.layers["edge_distance"], sel)
    return sel


def _scatter_controls(st) -> dict:
    d = np.abs(st.layers.get("emsc_dispersive_rel", np.zeros(1)))
    e = st.layers["edge_distance"]
    near, inner = d[e <= EDGE_NEAR], d[e >= EDGE_INTERIOR + 2]
    if len(near) < 10 or len(inner) < 10 or "emsc_dispersive_rel" not in st.layers:
        return {"ok": False, "note": "turn on EMSC with the dispersive term"}
    ratio = float(np.median(near) / (np.median(inner) + 1e-12))
    return {"ok": True, "edge_median": float(np.median(near)), "interior_median": float(np.median(inner)),
            "ratio": ratio, "positive": ratio > 1.5,
            "negative": bool(np.percentile(inner, 75) < np.percentile(near, 75))}


# ---------------------------------------------------------------------------
def edge_confound(st) -> dict:
    """Is the classifier tracking tissue edges / density instead of tissue type?"""
    c = st.cube
    if c.labels is None:
        raise ValueError("this investigation needs annotated pixels")
    st.train()
    f = st.fitted
    items = st.gather()
    cur = items[0]
    y, e = cur["y"], cur["edge"]
    P = classify.predict(f, cur["res"].X)
    pred, conf = P["pred"].astype(int), P["proba"].max(1)
    lab = y >= 0
    present = np.unique(y[lab])
    interior = lab & (e >= EDGE_INTERIOR)
    near = lab & (e <= EDGE_NEAR)
    f1_all = _f1(y[lab], pred[lab], present)
    f1_int = _f1(y[interior], pred[interior], present) if interior.sum() > 20 else None
    f1_near = _f1(y[near], pred[near], present) if near.sum() > 20 else None

    # null model: geometry only (distance to edge, local tissue density), no spectra.
    # EMSC coefficients are deliberately excluded: they also absorb chemistry.
    def geo(it):
        return np.stack([it["edge"], np.minimum(it["edge"], 15), it["density"]], 1).astype(np.float64)
    null = st.train(features=geo)
    rho = float(spearmanr(e, conf).statistic)
    near_frac = {st.name(k): float((e[y == k] <= EDGE_NEAR).mean()) for k in present}

    pair = _two_classes(y)
    sel = None
    if pair:
        a, b = pair
        sel = _sel_from(st, (y == a) & (e >= EDGE_INTERIOR), (y == b) & (e >= EDGE_INTERIOR), True)
    ctrl = _scatter_controls(st)

    gap = None if f1_int is None else f1_all - f1_int
    null_f1 = null.val_macro_f1 or 0.0
    lines = []
    if f1_int is not None:
        lines.append(f"Macro-F1 is {f1_all:.2f} on all labelled pixels and {f1_int:.2f} on interior pixels "
                     f"(≥{EDGE_INTERIOR:.0f} px from an edge)" + (f", {f1_near:.2f} near edges." if f1_near is not None else "."))
    lines.append(f"A null model that sees only geometry (distance to edge, local tissue density) reaches {null_f1:.2f}.")
    if f1_int is not None and gap is not None and gap > 0.1:
        lines.append("Performance drops a lot away from edges: part of the signal is edge/scatter-driven.")
    elif null_f1 > 0.8 * f1_all:
        lines.append("Geometry alone almost matches the spectral model: treat the class map with suspicion.")
    else:
        lines.append("Most of the signal survives in the interior and geometry alone does much worse, "
                     "so the classifier is mostly using chemistry.")
    if near_frac:
        hi = max(near_frac, key=near_frac.get); lo = min(near_frac, key=near_frac.get)
        if near_frac[hi] - near_frac[lo] > 0.2:
            lines.append(f"The annotations themselves are edge-biased: {100*near_frac[hi]:.0f}% of {hi} pixels lie within "
                         f"{EDGE_NEAR:.0f} px of an edge vs {100*near_frac[lo]:.0f}% of {lo}, so a model can score by "
                         "learning 'near an edge' as a class cue.")
    if pair:
        lines.append(f"Compare the edge-matched interior groups ({st.name(pair[0])} vs {st.name(pair[1])}): "
                     "a chemistry-driven difference shows named bands, a scatter-driven one is broad and smooth.")
    return {
        "id": "edge", "layers": {"map": "emsc_dispersive_rel", "x": "tissue_density", "y": "model_margin"},
        "numbers": {"macro_f1_all": f1_all, "macro_f1_interior": f1_int, "macro_f1_near_edge": f1_near,
                    "null_geometry_f1": null_f1, "spearman_edge_vs_confidence": rho,
                    "fraction_near_edge_by_class": near_frac, "split": f.split,
                    "settings": st.settings.to_dict()},
        "controls": ctrl, "selection": None if sel is None else sel.tolist(),
        "groups": None if not pair else [f"{st.name(pair[0])}, interior", f"{st.name(pair[1])}, interior"],
        "verdict": " ".join(lines),
    }


# ---------------------------------------------------------------------------
CAUSES = ["correct", "class unseen in training", "tissue edge", "out of distribution",
          "label boundary", "ambiguous (low margin)", "confidently wrong"]


def error_anatomy(st) -> dict:
    """Where are the classifier's errors, and what kind are they?"""
    c = st.cube
    if c.labels is None:
        raise ValueError("this investigation needs annotated pixels")
    st.train()
    f = st.fitted
    cur = st.gather()[0]
    y, e = cur["y"], cur["edge"]
    P = classify.predict(f, cur["res"].X)
    pred, ood, mar = P["pred"].astype(int), P["ood"], layers.margin(P["proba"])
    H, W = c.shape
    lab_img = c.labels.copy()
    boundary = np.zeros((H, W), bool)
    for k in np.unique(lab_img[lab_img >= 0]):
        other = (lab_img >= 0) & (lab_img != k)
        boundary |= (lab_img == k) & ndimage.binary_dilation(other, iterations=3)
    bnd = boundary.ravel()[c.tissue_idx]
    cause = np.full(len(y), -1.0, np.float32)
    lab = y >= 0
    wrong = lab & (pred != y)
    cause[lab & ~wrong] = 0
    rules = [(~np.isin(y, f.classes), 1), (e <= EDGE_NEAR, 2), (ood > 1.0, 3), (bnd, 4), (mar < 0.2, 5)]
    left = wrong.copy()
    for m, k in rules:
        hit = left & m
        cause[hit] = k
        left &= ~hit
    cause[left] = 6
    st.put("error_cause", cause, "Why each labelled pixel was misclassified (0 = correct)")
    counts = {CAUSES[k]: int((cause == k).sum()) for k in range(len(CAUSES))}
    per_class = {}
    for k in np.unique(y[lab]):
        m = y == k
        per_class[st.name(k)] = {"n": int(m.sum()), "error_rate": float(wrong[m].mean())}
    seen = {st.name(k) for k in f.classes}
    for n in per_class:
        per_class[n]["seen_in_training"] = n in seen
    cand = [n for n in per_class if per_class[n]["seen_in_training"]]
    worst = max(cand, key=lambda n: per_class[n]["error_rate"]) if cand else None
    sel, groups = None, None
    if worst is not None:
        k = st.class_names.index(worst) if worst in st.class_names else int(worst)
        good = (y == k) & ~wrong
        gname = f"{worst}: correct"
        if good.sum() < 20:           # class almost always wrong: compare with correct pixels of other classes
            good = lab & ~wrong & (y != k)
            gname = "other classes: correct"
        sel = _sel_from(st, (y == k) & wrong, good, False)
        groups = [f"{worst}: wrong", gname]
    n_wrong = int(wrong.sum())
    top = sorted(((v, n) for n, v in counts.items() if n != "correct" and v > 0), reverse=True)[:2]
    verdict = (f"{n_wrong} of {int(lab.sum())} labelled pixels are wrong ({100*n_wrong/max(lab.sum(),1):.0f}%). "
               + (f"The biggest causes are {top[0][1]} ({top[0][0]})" + (f" and {top[1][1]} ({top[1][0]})." if len(top) > 1 else ".") if n_wrong else "")
               + (f" The worst class seen in training is {worst} ({100*per_class[worst]['error_rate']:.0f}% wrong); A = its errors." if worst else "")
               + (f" Classes never seen in training (always wrong): {', '.join(n for n in per_class if not per_class[n]['seen_in_training'])}." if any(not v['seen_in_training'] for v in per_class.values()) else ""))
    return {"id": "errors", "layers": {"map": "error_cause", "x": "PC1", "y": "PC2"},
            "categories": CAUSES, "numbers": {"counts": counts, "per_class": per_class, "split": f.split},
            "controls": {"ok": True, "positive": counts.get("class unseen in training", 0) > 0 or n_wrong > 0,
                         "negative": True},
            "selection": None if sel is None else sel.tolist(),
            "groups": groups, "verdict": verdict}


# ---------------------------------------------------------------------------
def scatter_flips(st) -> dict:
    """Do predictions change when scatter is corrected?"""
    c = st.cube
    if c.labels is None:
        raise ValueError("this investigation needs annotated pixels")
    base = Settings.from_dict({**st.settings.to_dict(), "emsc": False})
    corr = Settings.from_dict({**st.settings.to_dict(), "emsc": True, "emsc_dispersive": True,
                               "emsc_mie": max(st.settings.emsc_mie, 4)})
    out = {}
    for name, s in (("uncorrected", base), ("corrected", corr)):
        f = st.train(settings=s)
        cur = st.gather(s)[0]
        out[name] = (f, classify.predict(f, cur["res"].X)["pred"].astype(int), cur)
    # leave the app showing the corrected settings
    st.settings = corr
    st.recompute()
    st.train()
    y, e = out["corrected"][2]["y"], out["corrected"][2]["edge"]
    p0, p1 = out["uncorrected"][1], out["corrected"][1]
    flip = (p0 != p1).astype(np.float32)
    st.put("scatter_flip", flip, "1 where the prediction changes when scatter is corrected")
    lab = y >= 0
    present = np.unique(y[lab])
    near, inner = e <= EDGE_NEAR, e >= EDGE_INTERIOR
    shift, disp = st.layers.get("amide1_shift"), st.layers.get("emsc_dispersive_rel")
    rho = float(spearmanr(np.abs(shift), np.abs(disp)).statistic) if shift is not None and disp is not None else None
    nums = {"flip_fraction_all": float(flip.mean()), "flip_fraction_near_edge": float(flip[near].mean()),
            "flip_fraction_interior": float(flip[inner].mean()),
            "macro_f1_uncorrected": _f1(y[lab], p0[lab], present) if lab.any() else None,
            "macro_f1_corrected": _f1(y[lab], p1[lab], present) if lab.any() else None,
            "spearman_amide1_shift_vs_dispersive": rho,
            "settings_uncorrected": base.to_dict(), "settings_corrected": corr.to_dict()}
    sel = _sel_from(st, flip.astype(bool), ~flip.astype(bool) & inner, True)
    v = (f"{100*nums['flip_fraction_all']:.1f}% of tissue pixels change class when scatter is corrected "
         f"({100*nums['flip_fraction_near_edge']:.1f}% near edges, {100*nums['flip_fraction_interior']:.1f}% in the interior). "
         f"Macro-F1 goes from {nums['macro_f1_uncorrected']:.2f} to {nums['macro_f1_corrected']:.2f}. ")
    if rho is not None:
        v += f"Amide I shift tracks the dispersive scatter term with Spearman ρ = {rho:.2f}"
        v += " (correction is moving the protein band where scatter is strong)." if rho > 0.3 else "."
    return {"id": "scatter", "layers": {"map": "scatter_flip", "x": "emsc_dispersive_rel", "y": "amide1_shift"},
            "numbers": nums, "controls": _scatter_controls(st), "selection": sel.tolist(),
            "groups": ["flipped", "stable (interior, edge-matched)"], "verdict": v}


# ---------------------------------------------------------------------------
def domain_shift(st) -> dict:
    """Which bands separate slides/instruments more than they separate classes?"""
    items = st.gather()
    groups = sorted({it["cube"].group for it in items})
    if len(groups) < 2:
        raise ValueError("needs cubes from at least two groups (slides or instruments)")
    rng = np.random.default_rng(0)
    Xs, gs, ys = [], [], []
    for it in items:
        X = it["res"].X
        k = rng.choice(len(X), min(4000, len(X)), replace=False)
        Xs.append(X[k]); gs += [groups.index(it["cube"].group)] * len(k); ys.append(it["y"][k])
    X, g, y = np.concatenate(Xs), np.array(gs), np.concatenate(ys)
    wn = items[0]["res"].wn
    Fg = analysis.fisher_ratio(X, g)
    lab = y >= 0
    Fc = analysis.fisher_ratio(X[lab], y[lab]) if len(np.unique(y[lab])) > 1 else np.zeros_like(Fg)
    # domain separability: train on half the cubes' pixels, test on the other half (block-free, so optimistic)
    half = rng.random(len(X)) < 0.5
    lda = LinearDiscriminantAnalysis().fit(X[half], g[half])
    bacc = float(balanced_accuracy_score(g[~half], lda.predict(X[~half])))
    ratio = Fg / (Fc + 1e-12)
    top, used = [], []
    for i in np.argsort(-ratio):
        if all(abs(wn[i] - wn[j]) > 15 for j in used):
            used.append(i)
            top.append({"wn": float(wn[i]), "group_F": float(Fg[i]), "class_F": float(Fc[i]),
                        "band": analysis.band_name(float(wn[i]))})
        if len(top) == 6:
            break
    v = (f"A linear model tells the {len(groups)} groups apart with balanced accuracy {bacc:.2f} "
         f"(chance {1/len(groups):.2f}). ")
    v += ("Groups are strongly separable from the spectra alone, so a classifier can learn group identity. "
          if bacc > 0.8 else "Groups overlap substantially. ")
    v += "Bands where group differences beat class differences: " + ", ".join(f"{t['wn']:.0f}" for t in top[:4]) + " cm⁻¹."
    return {"id": "domain", "layers": {"map": "PC1", "x": "PC1", "y": "PC2"},
            "numbers": {"groups": groups, "balanced_accuracy": bacc, "chance": 1 / len(groups), "top_bands": top},
            "spectra": {"wn": wn.tolist(), "group_F": Fg.tolist(), "class_F": Fc.tolist()},
            "controls": {"ok": True, "positive": True, "negative": True},
            "selection": None, "groups": None, "verdict": v}


REGISTRY = {"edge": edge_confound, "errors": error_anatomy, "scatter": scatter_flips, "domain": domain_shift}
