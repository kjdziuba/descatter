"""E1d data generators: known model error injected where `forward` computes qext.

docs/EXPERIMENTS.md, E1d (APPROVED 2026-12-01).

**These generate DATA ONLY.** Every E1d arm is fitted with E1c's idealised
model — one homogeneous sphere, exact Mie — so none of this may ever be called
inside a fit. `assert_generators_not_in_fit()` exists to make that checkable,
and the runner calls each generator exactly once per case.

Conventions, both verified against `miepython` before use:

- **scattnlay takes m = n + ik**, the opposite sign to miepython's `n - ik`.
  Matched to eight digits in the homogeneous limit.
- **miepython's `i_unpolarized(..., norm="qsca")`** integrates over 4π to
  Q_sca exactly, which is what makes the NA arm's bookkeeping simple.
"""

from __future__ import annotations

import numpy as np

__all__ = [
    "qext_polydisperse",
    "qsca_collected",
    "qext_na",
    "qext_core_shell",
    "GENERATOR_CALLS",
]

#: incremented by every generator call, so a test can prove the fit never calls one
GENERATOR_CALLS = {"P": 0, "N": 0, "C": 0}


def _mie_q(nu: np.ndarray, a_um: float, n: np.ndarray, k: np.ndarray):
    """(Qext, Qsca) for a homogeneous sphere, miepython convention m = n - ik."""
    import miepython

    x = 2.0 * np.pi * a_um * 1e-4 * np.asarray(nu, dtype=float)
    m = np.asarray(n, dtype=float) - 1j * np.asarray(k, dtype=float)
    qext, qsca, _, _ = miepython.efficiencies_mx(m, x)
    return np.asarray(qext, float), np.asarray(qsca, float)


# --------------------------------------------------------------------------
# P: polydispersity
# --------------------------------------------------------------------------
def qext_polydisperse(nu, a_um: float, n, k, s: float, n_nodes: int = 21) -> np.ndarray:
    """Gaussian radius distribution, mean ``a_um``, relative SD ``s``, truncated
    at ±3 SD.

    Returns the area-weighted effective efficiency ``<a^2 Q(a)> / <a^2>``, so a
    fitted ``phi`` keeps its meaning as a geometric fill factor.
    """
    GENERATOR_CALLS["P"] += 1
    if s <= 0:
        return _mie_q(nu, a_um, n, k)[0]
    t, w = np.polynomial.legendre.leggauss(n_nodes)
    radii = a_um * (1.0 + s * 3.0 * t)                 # +/-3 SD, uniform nodes
    weight = w * np.exp(-0.5 * (3.0 * t) ** 2)          # Gaussian density
    keep = radii > 0
    radii, weight = radii[keep], weight[keep]
    aw = weight * radii**2                              # area weighting
    aw = aw / aw.sum()
    out = np.zeros(np.shape(nu), dtype=float)
    for r, wt in zip(radii, aw):
        out += float(wt) * _mie_q(nu, float(r), n, k)[0]
    return out


# --------------------------------------------------------------------------
# N: finite collection numerical aperture
# --------------------------------------------------------------------------
def qsca_collected(nu, a_um: float, n, k, na: float) -> np.ndarray:
    """Scattered efficiency reaching the detector within half-angle asin(NA).

    ``2*pi * int_{cos(theta_max)}^{1} i_unpolarized(mu) dmu`` with miepython's
    ``norm="qsca"``, which integrates over the full sphere to Q_sca.
    """
    import miepython

    if na <= 0:
        return np.zeros(np.shape(nu), dtype=float)
    mu_min = float(np.sqrt(max(0.0, 1.0 - na**2)))      # cos(asin(NA))
    mu = np.linspace(mu_min, 1.0, 801)
    x = 2.0 * np.pi * a_um * 1e-4 * np.asarray(nu, dtype=float)
    nn, kk = np.asarray(n, float), np.asarray(k, float)
    out = np.empty(x.size, dtype=float)
    for i in range(x.size):
        inten = np.ravel(miepython.i_unpolarized(nn[i] - 1j * kk[i], float(x[i]),
                                                 mu, norm="qsca"))
        out[i] = 2.0 * np.pi * np.trapezoid(inten, mu)
    return out


def qext_na(nu, a_um: float, n, k, na: float) -> np.ndarray:
    """Apparent extinction when forward scatter inside the NA is recollected."""
    GENERATOR_CALLS["N"] += 1
    qext, _ = _mie_q(nu, a_um, n, k)
    return qext - qsca_collected(nu, a_um, n, k, na)


# --------------------------------------------------------------------------
# C: core-shell
# --------------------------------------------------------------------------
def qext_core_shell(nu, a_um: float, n, k, q: float, dn: float) -> np.ndarray:
    """Coated sphere: outer radius ``a_um``, core radius ``q * a_um``.

    Shell index ``n``, core index ``n + dn``; the SAME chemistry ``k`` in both,
    as E1d specifies. scattnlay's sign convention is m = n + ik.
    """
    GENERATOR_CALLS["C"] += 1
    import scattnlay

    nu = np.asarray(nu, dtype=float)
    x_out = 2.0 * np.pi * a_um * 1e-4 * nu
    x_in = np.clip(q, 1e-9, 1.0 - 1e-12) * x_out
    nn, kk = np.asarray(n, float), np.asarray(k, float)
    m_shell = nn + 1j * kk                               # scattnlay: n + ik
    m_core = (nn + dn) + 1j * kk
    xs = np.column_stack([x_in, x_out])
    ms = np.column_stack([m_core, m_shell])
    res = scattnlay.scattnlay(xs, ms)
    return np.asarray(np.ravel(res[1]), dtype=float)


def assert_generators_not_in_fit(before: dict, after: dict) -> None:
    """Raise if any generator was called between two snapshots of the counter.

    The fit must use E1c's homogeneous model only (mac, 2026-12-01). Call this
    around a fit to prove it.
    """
    moved = {k: after[k] - before[k] for k in before if after[k] != before[k]}
    if moved:
        raise AssertionError(
            f"E1d generators were called during a fit: {moved}. Every arm must be "
            "fitted with E1c's homogeneous exact-Mie model; the generators make "
            "data only, once per case.")
