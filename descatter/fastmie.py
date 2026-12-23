"""Batched exact Mie (solid and coated spheres) with annular collection, in torch.

Path 3 (docs/EXPERIMENTS.md, "P3") needs ~10^6 spectra, and `aperture.q_coll_fast`
loops over wavenumbers in numpy. This module evaluates the same quantities for a
flat batch of (x, m) points at once. `tests/test_fastmie.py` holds it to miepython,
scattnlay and `aperture.q_coll_fast`.

Sign convention in the public functions: m = n - ik, as in `physics` and miepython.
Internally the m = n + ik (Bohren and Huffman) convention is used.
"""

from __future__ import annotations

import numpy as np
import torch

__all__ = ["CollectionKernel", "mie_ab", "q_ext", "q_coll", "q_app"]

C = torch.complex128


def _n_terms(x: torch.Tensor) -> torch.Tensor:
    return torch.floor(x + 4.05 * x ** (1.0 / 3.0) + 2.0)


def _log_derivative(z: torch.Tensor, n_max: int) -> torch.Tensor:
    """D_n(z) = psi_n'/psi_n for n = 0..n_max by downward recurrence."""
    n_start = max(n_max, int(z.abs().max().item())) + 16
    d = torch.zeros_like(z)
    out = [None] * (n_max + 1)
    for n in range(n_start, 0, -1):
        r = n / z
        d = r - 1.0 / (d + r)            # this is D_{n-1}
        if n - 1 <= n_max:
            out[n - 1] = d
    return torch.stack(out)


def _psi_xi_real(x: torch.Tensor, n_max: int):
    """psi_n and xi_n = psi_n - i chi_n at real x, n = 0..n_max (upward)."""
    psi_m, psi = torch.cos(x), torch.sin(x)
    chi_m, chi = -torch.sin(x), torch.cos(x)
    ps, ch = [psi], [chi]
    for n in range(1, n_max + 1):
        f = (2 * n - 1) / x
        psi_m, psi = psi, f * psi - psi_m
        chi_m, chi = chi, f * chi - chi_m
        ps.append(psi)
        ch.append(chi)
    ps, ch = torch.stack(ps), torch.stack(ch)
    return ps, torch.complex(ps, -ch)


def _psi_zeta_ratio(z: torch.Tensor, d1: torch.Tensor, n_max: int):
    """D3_n(z) = zeta_n'/zeta_n and psi_n/zeta_n, zeta = psi - i chi, complex z.

    psi comes from the stable downward ratios in ``d1``; zeta is the growing
    solution, so its upward recurrence is stable.
    """
    psi = torch.sin(z)
    zm, zeta = torch.cos(z) + 1j * torch.sin(z), torch.sin(z) - 1j * torch.cos(z)
    d3, q = [zm / zeta], [psi / zeta]
    for n in range(1, n_max + 1):
        psi = psi / (d1[n] + n / z)
        zm, zeta = zeta, (2 * n - 1) / z * zeta - zm
        d3.append(zm / zeta - n / z)
        q.append(psi / zeta)
    return torch.stack(d3), torch.stack(q)


def mie_ab(x: torch.Tensor, m: torch.Tensor, m_core: torch.Tensor | None = None,
           q_core: torch.Tensor | float | None = None):
    """Mie coefficients a_n, b_n (n = 1..N, first axis) for flat inputs.

    ``m_core`` and ``q_core`` (core radius / outer radius) make a coated sphere
    whose shell index is ``m``. Orders above each point's own Wiscombe cut are
    zeroed, so one batch can mix size parameters.
    """
    x = x.to(torch.float64)
    mb = m.to(C).conj()
    n_cut = _n_terms(x)
    N = int(n_cut.max().item())
    ns = torch.arange(0, N + 1, dtype=torch.float64, device=x.device)[:, None]
    psi, xi = _psi_xi_real(x, N)
    d2 = _log_derivative(mb * x, N)
    if m_core is None:
        ha = hb = d2
    else:
        mc = m_core.to(C).conj()
        xc = x * torch.as_tensor(q_core, dtype=torch.float64, device=x.device)
        dc = _log_derivative(mc * xc, N)
        z1, z2 = mb * xc, mb * x
        d1 = _log_derivative(z1, N)
        d3_1, r1 = _psi_zeta_ratio(z1, d1, N)
        d3_2, r2 = _psi_zeta_ratio(z2, d2, N)
        Q = r1 / r2
        g1, g2 = mb * dc - mc * d1, mb * dc - mc * d3_1
        ha = (g2 * d2 - Q * g1 * d3_2) / (g2 - Q * g1)
        g1, g2 = mc * dc - mb * d1, mc * dc - mb * d3_1
        hb = (g2 * d2 - Q * g1 * d3_2) / (g2 - Q * g1)
    ta = (ha / mb + ns / x)[1:]
    tb = (hb * mb + ns / x)[1:]
    a = (ta * psi[1:] - psi[:-1]) / (ta * xi[1:] - xi[:-1])
    b = (tb * psi[1:] - psi[:-1]) / (tb * xi[1:] - xi[:-1])
    keep = ns[1:] <= n_cut
    zero = torch.zeros((), dtype=C, device=x.device)
    return torch.where(keep, a, zero), torch.where(keep, b, zero)


def q_ext(x, a, b):
    n = torch.arange(1, a.shape[0] + 1, dtype=torch.float64, device=x.device)[:, None]
    return 2.0 / x**2 * ((2 * n + 1) * (a + b).real).sum(0)


class CollectionKernel:
    """The geometry of `aperture.AperturePrecompute` folded into two matrices.

    Q_coll = 2 pi int i(mu) K(mu) dmu is a quadratic form in (a, b): with
    S+- = S1 +- S2, |S1|^2 + |S2|^2 = (|S+|^2 + |S-|^2)/2, and S+- only involve
    (a +- b) and (pi_n +- tau_n).
    """

    def __init__(self, pre):
        n = np.arange(1, pre.n_max + 1)
        c = ((2 * n + 1) / (n * (n + 1)))[:, None]
        p, t = c * pre.pi_n, c * pre.tau_n
        self.plus = torch.as_tensor(((p + t) * pre._w) @ (p + t).T)
        self.minus = torch.as_tensor(((p - t) * pre._w) @ (p - t).T)
        self.mean_cos = pre.mean_cos


def q_coll(x, a, b, ker: CollectionKernel):
    N = a.shape[0]
    out = 0.0
    for v, G in ((a + b, ker.plus[:N, :N]), (a - b, ker.minus[:N, :N])):
        G = G.to(x.device)
        for part in (v.real, v.imag):
            out = out + (part * (G @ part)).sum(0)
    return 0.5 * out / x**2


def q_app(x, m, ker: CollectionKernel | None, m_core=None, q_core=None):
    """Q_ext minus the scattered light the instrument collects again."""
    a, b = mie_ab(x, m, m_core, q_core)
    q = q_ext(x, a, b)
    return q if ker is None else q - q_coll(x, a, b, ker)
