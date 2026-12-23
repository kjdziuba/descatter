"""Exact Mie efficiencies in PyTorch: batched, differentiable, GPU-ready.

`physics.qext_mie` (miepython) is numpy-only, so nothing could be trained
through the exact optics; only the van de Hulst approximation had gradients.
This module gives the same numbers with autograd in the radius, ``n`` and ``k``.
Written from the textbook series (Bohren & Huffman 1983, ch. 4) and checked
against miepython in tests/test_mie_torch.py. PyMieDiff (arXiv:2512.08614)
does something similar but is GPL-3, so no code was taken from it.

Conventions are those of `physics`: ``m = n - i k``, float64 throughout. Do not
run this in float32: the Neumann functions span far more than its range.

**Collected light without an angular grid.** With ``S+- = S1 +- S2``,

    S+ = sum_n c_n (a_n + b_n) (pi_n + tau_n)
    S- = sum_n c_n (a_n - b_n) (pi_n - tau_n),   c_n = (2n+1)/(n(n+1)),

so for any collection kernel K(mu) (see `aperture`)

    Q_coll = (1/x^2) int (|S1|^2 + |S2|^2) K dmu
           = (1/2x^2) (u^H G+ u + v^H G- v),
    G+-_{nm} = int (pi+-tau)_n (pi+-tau)_m K dmu,

with ``u_n = c_n (a_n + b_n)`` and ``v_n = c_n (a_n - b_n)``. ``G+-`` holds
everything about the microscope and is computed once per geometry.
"""

from __future__ import annotations

import torch

from descatter.physics import DTYPE, UM_TO_CM

__all__ = ["n_terms", "mie_ab", "q_ext_sca", "q_collected", "sphere_mx"]


def n_terms(x_max: float) -> int:
    """Wiscombe's number of terms, for the largest size parameter in a batch."""
    return int(x_max + 4.05 * x_max ** (1.0 / 3.0) + 2.0) + 1


def sphere_mx(nu: torch.Tensor, a_um: torch.Tensor, n: torch.Tensor,
              k: torch.Tensor, n_m: float | torch.Tensor):
    """(relative complex index, in-medium size parameter)."""
    x = 2.0 * torch.pi * a_um * UM_TO_CM * nu * n_m
    x, n_rel, k_rel = torch.broadcast_tensors(x, n / n_m, k / n_m)
    return torch.complex(n_rel, -k_rel), x


def _log_derivative(z: torch.Tensor, n_max: int, start: int) -> list[torch.Tensor]:
    """``D_n(z) = psi_n'(z)/psi_n(z)`` for n = 1..n_max, by downward recurrence."""
    d = torch.zeros_like(z)
    out: list[torch.Tensor] = []
    for n in range(start, 0, -1):          # D_{n-1} from D_n
        if n <= n_max:
            out.append(d)
        r = n / z
        d = r - 1.0 / (d + r)
    return out[::-1]


def mie_ab(m: torch.Tensor, x: torch.Tensor, n_max: int | None = None):
    """Mie coefficients ``a_n, b_n``, stacked on a new last axis (n = 1..n_max).

    ``psi_n`` comes from its downward log-derivative rather than the upward
    recurrence, which is unstable for n > x. That matters in a batch, where a
    small sphere shares ``n_max`` with a large one.
    """
    if n_max is None:
        n_max = n_terms(float(x.detach().max()))
    mc = m.conj()                          # Bohren & Huffman use n + ik
    z = mc * x
    start = max(n_max, int(z.detach().abs().max())) + 16
    d_in = _log_derivative(z, n_max, start)
    d_x = _log_derivative(x, n_max, start)

    psi_prev, chi_prev2, chi_prev = torch.sin(x), -torch.sin(x), torch.cos(x)
    a_list, b_list = [], []
    for n in range(1, n_max + 1):
        nx = n / x
        psi = psi_prev / (d_x[n - 1] + nx)
        chi = (2 * n - 1) / x * chi_prev - chi_prev2
        xi = torch.complex(psi, -chi)
        xi_prev = torch.complex(psi_prev, -chi_prev)
        ta = d_in[n - 1] / mc + nx
        tb = d_in[n - 1] * mc + nx
        a_list.append((ta * psi - psi_prev) / (ta * xi - xi_prev))
        b_list.append((tb * psi - psi_prev) / (tb * xi - xi_prev))
        psi_prev, chi_prev2, chi_prev = psi, chi_prev, chi
    return torch.stack(a_list, -1), torch.stack(b_list, -1)


def q_ext_sca(a: torch.Tensor, b: torch.Tensor, x: torch.Tensor):
    """(Q_ext, Q_sca) from the coefficients."""
    w = 2.0 * torch.arange(1, a.shape[-1] + 1, dtype=DTYPE, device=x.device) + 1.0
    q_ext = 2.0 / x**2 * ((a + b).real * w).sum(-1)
    q_sca = 2.0 / x**2 * ((a.abs() ** 2 + b.abs() ** 2) * w).sum(-1)
    return q_ext, q_sca


def q_collected(a: torch.Tensor, b: torch.Tensor, x: torch.Tensor,
                g_plus: torch.Tensor, g_minus: torch.Tensor) -> torch.Tensor:
    """Scattered efficiency that re-enters the objective.

    ``g_plus``/``g_minus`` come from `optics.Geometry.matrices`; they may carry
    leading batch axes, one geometry per spectrum.
    """
    n_max = a.shape[-1]
    if g_plus.shape[-1] < n_max:
        raise ValueError(f"geometry has {g_plus.shape[-1]} terms, need {n_max}")
    n = torch.arange(1, n_max + 1, dtype=DTYPE, device=x.device)
    c = (2 * n + 1) / (n * (n + 1))
    out = 0.0
    for coef, g in ((c * (a + b), g_plus), (c * (a - b), g_minus)):
        g = g[..., :n_max, :n_max]
        # G is real and symmetric, so u^H G u splits into real and imaginary parts
        out = out + ((coef.real @ g) * coef.real).sum(-1)
        out = out + ((coef.imag @ g) * coef.imag).sum(-1)
    return out / (2.0 * x**2)
