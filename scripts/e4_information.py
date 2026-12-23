"""E4 design check: what can a second microscope add, before training anything?

Exploratory, noise-free, one sphere in paraffin. Not a deciding run and it sets
no verdict. Three questions, per radius and contrast:

1. Precision. Cramer-Rao SD of the radius from FTIR alone, FTIR measured
   twice, and FTIR + QCL. "Twice" is the control: it has the same amount of
   light as two views but no new optics, so only a gain beyond it is due to the
   second instrument being different.
2. Wrong optics. Data made with one obscuration (or QCL illumination NA), fitted
   with another. How far does the radius move, and does the misfit show it?
3. Self-calibration. The same, with the optics fitted as free parameters.

Chemistry is run two ways: E1's two parameters, and 14 free band heights.
Classes follow E1d: ROBUST |b| <= 10 %, else FLAGGED if the misfit exceeds
delta_crit and SILENT if not. The noise is E1's rule, the same for both
instruments (assumed: no usable QCL figure exists yet).

    python scripts/e4_information.py
"""

from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache

import numpy as np
import torch
from scipy.interpolate import CubicSpline
from scipy.optimize import brentq
from scipy.stats import chi2, ncx2

from descatter import medium as md
from descatter import mie_torch as mt
from descatter import optics as op
from descatter import physics as ph
from descatter.provenance import Run

NU = ph.wavenumber_grid()
KEEP = ((NU < 1340.0) | (NU > 1490.0)).numpy()
NU_EXT, PAD = ph.extended_wavenumber_grid(NU)
TRUE_EPS, TRUE_ILL = op.FTIR.geometry.eps_col, op.QCL.geometry.na_ill
OSC = ph.oscillator_table(0.1)
CENTRES = torch.tensor([o[0] for o in OSC], dtype=ph.DTYPE)
FWHM = torch.tensor([o[1] for o in OSC], dtype=ph.DTYPE)
PEAKS = np.array([o[2] for o in OSC])
E1_BASIS = np.stack([[o[2] for o in ph.oscillator_table(f)] for f in (0.0, 1.0)])
N_MAX = 32
STEP = float(NU[1] - NU[0])
INSTRUMENTS = {"ftir": op.FTIR, "qcl": op.QCL}


KNOTS = np.linspace(0.05, 0.90, 86)


@lru_cache(maxsize=None)
def _spline(name: str) -> CubicSpline:
    """(G+, G-, <cos theta>) against the one uncertain number of an instrument.

    A fit with free optics needs a new geometry at every step, and building one
    costs more than the spectra do. Checked in tests/test_e4_information.py.
    """
    rows = []
    for v in KNOTS:
        g = (op.FTIR.with_geometry(eps_col=v, eps_ill=v) if name == "ftir"
             else op.QCL.with_geometry(na_ill=v)).geometry
        gp, gm = g.matrices(N_MAX, n_mu=1501)
        rows.append(np.concatenate([gp.numpy().ravel(), gm.numpy().ravel(), [g.mean_cos()]]))
    return CubicSpline(KNOTS, np.stack(rows))


def delta_crit(ndof: int) -> float:
    """E1d's rule: the misfit at which half of all noisy fits exceed the 95 %
    point of chi-square."""
    q = chi2.ppf(0.95, ndof)
    return float(brentq(lambda d: ncx2.cdf(q, ndof, d) - 0.5, 1.0, 500.0))


def spectra(P: np.ndarray, views: tuple[str, ...], chem: str) -> np.ndarray:
    """Rows of P: a, n_inf, phi, eps, na_ill, chemistry..., (offset, slope) per view."""
    nc = 2 if chem == "e1" else len(OSC)
    c = P[:, 5:5 + nc]
    if chem == "e1":                       # f_beta, amplitude
        peaks = c[:, 1:] * ((1 - c[:, :1]) * E1_BASIS[0] + c[:, :1] * E1_BASIS[1])
    else:                                  # heights relative to the truth
        peaks = c * PEAKS
    pk = torch.as_tensor(peaks, dtype=ph.DTYPE)
    cen, wid = CENTRES.expand(len(P), -1), FWHM.expand(len(P), -1)
    k_ext = ph.lorentz_k(NU_EXT, cen, wid, pk)
    k = k_ext[:, PAD:PAD + len(NU)]
    n = torch.as_tensor(P[:, 1:2]) + ph.kk_dn(k_ext, 1.0)[:, PAD:PAD + len(NU)]
    base = P[:, 5 + nc:].reshape(len(P), len(views), 2)
    lin = ((NU - NU.mean()) / 1000.0).numpy()
    a_um, phi = torch.as_tensor(P[:, 0]), torch.as_tensor(P[:, 2])
    m, x = mt.sphere_mx(NU, a_um[:, None], n, k, md.WAX_N)
    a, b = mt.mie_ab(m, x)
    q_ext, _ = mt.q_ext_sca(a, b, x)
    out = np.empty((len(P), len(views), len(NU)))
    done: dict[str, np.ndarray] = {}
    for i, v in enumerate(views):
        if v not in done:
            flat = torch.as_tensor(_spline(v)(P[:, 3 if v == "ftir" else 4]))
            g = flat[:, :-1].reshape(len(P), 2, N_MAX, N_MAX)
            done[v] = op.to_absorbance(q_ext - mt.q_collected(a, b, x, g[:, 0], g[:, 1]), phi / flat[:, -1],
                                       STEP, INSTRUMENTS[v].fwhm_cm1).numpy()
        out[:, i] = done[v]
    out += base[..., :1] + base[..., 1:] * lin
    return out[..., KEEP].reshape(len(P), -1)


def truth(a_um: float, contrast: float, views, chem: str) -> np.ndarray:
    c = [0.1, 1.0] if chem == "e1" else [1.0] * len(OSC)
    return np.array([a_um, md.WAX_N + contrast, 0.20, TRUE_EPS, TRUE_ILL, *c,
                     *[0.0, 0.0] * len(views)])


def steps(p: np.ndarray) -> np.ndarray:
    h = np.full(len(p), 1e-4)
    h[3:5] = 1e-3
    return h


def jac(p, free, views, chem):
    h = steps(p)
    P = np.concatenate([np.stack([p + s * h[j] * np.eye(len(p))[j] for j in free])
                        for s in (1, -1)])
    Y = spectra(P, views, chem)
    n = len(free)
    return ((Y[:n] - Y[n:]) / (2 * h[free])[:, None]).T


def free_set(p, views, fit_optics: bool):
    drop = set() if fit_optics else {3, 4}
    if "ftir" not in views:
        drop.add(3)
    if "qcl" not in views:
        drop.add(4)
    return np.array([j for j in range(len(p)) if j not in drop])


def crlb(p, sigma, views, chem, fit_optics):
    J = jac(p, free_set(p, views, fit_optics), views, chem) / sigma
    s = np.linalg.norm(J, axis=0)
    cov = np.linalg.pinv((J / s).T @ (J / s), rcond=1e-14, hermitian=True)
    return np.sqrt(np.diag(cov)) / s


def refit(y, p0, sigma, views, chem, fit_optics, iters=25):
    """Levenberg-Marquardt from p0. Returns the fit, chi2, and convergence."""
    free, p, lam = free_set(p0, views, fit_optics), p0.copy(), 1e-3
    r = (y - spectra(p[None], views, chem)[0]) / sigma
    c = r @ r
    for _ in range(iters):
        J = jac(p, free, views, chem) / sigma
        s = np.linalg.norm(J, axis=0)
        H, g = (J / s).T @ (J / s), (J / s).T @ r
        for _ in range(8):
            q = p.copy()
            q[free] += np.linalg.solve(H + lam * np.eye(len(free)), g) / s
            q[3:5] = np.clip(q[3:5], 0.05, 0.9)
            rq = (y - spectra(q[None], views, chem)[0]) / sigma
            cq = rq @ rq                   # nan if unphysical: never accepted
            if cq < c:
                break
            lam *= 10
        else:
            return p, c, True
        done = c - cq < 1e-4 * max(1.0, c) and lam <= 1e-3
        p, r, c, lam = q, rq, cq, max(lam / 10, 1e-9)
        if done:
            return p, c, True
    return p, c, False


VIEWS = {"FTIR": ("ftir",), "FTIR twice": ("ftir", "ftir"), "FTIR + QCL": ("ftir", "qcl")}
ERRORS = [("eps", 3, d) for d in (-0.10, -0.05, 0.05, 0.10)] + \
         [("qcl_ill", 4, d) for d in (-0.15, 0.15)]


def case(args):
    torch.set_num_threads(1)
    a, contrast, chem, name = args
    views = VIEWS[name]
    sigma = ph.sigma_for_radius(a)
    p = truth(a, contrast, views, chem)
    rec = {"a": a, "contrast": contrast, "chem": chem, "views": name, "sigma": sigma}
    for fo in (False, True):
        key = "free" if fo else "known"
        sd = crlb(p, sigma, views, chem, fo)
        rec[f"sd_a_pct_{key}"] = 100 * sd[0] / a
        if fo:
            rec["sd_eps_free"] = float(sd[3])
    ndof = KEEP.sum() * len(views) - len(free_set(p, views, False))
    rec["delta_crit"] = delta_crit(ndof)
    y0 = spectra(p[None], views, chem)[0]
    pc, c, _ = refit(y0, p * np.r_[1.05, 1.003, 0.97, np.ones(len(p) - 3)], sigma,
                     views, chem, False)
    rec["control_b_pct"], rec["control_delta"] = 100 * (pc[0] / a - 1), c
    rec["errors"] = []
    for label, j, d in ERRORS:
        if label == "qcl_ill" and "qcl" not in views:
            continue
        pt = p.copy()
        pt[j] += d
        y = spectra(pt[None], views, chem)[0]
        for fo in (False, True):
            pf, c, conv = refit(y, p, sigma, views, chem, fo)
            b = 100 * (pf[0] / a - 1)
            cls = "ROBUST" if abs(b) <= 10 else ("FLAGGED" if c > rec["delta_crit"] else "SILENT")
            rec["errors"].append(dict(param=label, offset=d, optics_free=fo, b_pct=b,
                                      delta=c, cls=cls, converged=conv))
    return rec


def main():
    grid = [(a, c, ch, v) for ch in ("e1", "bands") for c in (0.06, -0.04)
            for a in (3.0, 4.0) for v in VIEWS]
    with Run("e4", "information", config={"grid": grid, "errors": ERRORS, "exploratory": True,
                                          "ftir": repr(op.FTIR), "qcl": repr(op.QCL)}) as run:
        with ProcessPoolExecutor(4) as ex:
            recs = list(ex.map(case, grid))
        (run.dir / "information.json").write_text(json.dumps(recs, indent=1, default=float) + "\n")
    for r in recs:
        print(f"{r['chem']:5s} {r['contrast']:+.2f} a={r['a']} {r['views']:11s} "
              f"SD(a) {r['sd_a_pct_known']:6.2f}% | optics free {r['sd_a_pct_free']:7.2f}% "
              f"SD(eps) {r['sd_eps_free']:.3f} | control {r['control_b_pct']:+.3f}% "
              f"{r['control_delta']:.1e} | crit {r['delta_crit']:.0f}")
        for e in r["errors"]:
            print(f"      {e['param']:8s}{e['offset']:+.2f} {'free ' if e['optics_free'] else 'fixed'}"
                  f" b {e['b_pct']:+7.1f}% delta {e['delta']:9.2f} {e['cls']}"
                  f"{'' if e['converged'] else '  NOT CONVERGED'}")


if __name__ == "__main__":
    main()
