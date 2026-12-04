"""Mie and ADA for a sphere in a non-absorbing medium (E1e).

docs/EXPERIMENTS.md -> E1e. PCUK2023 was measured in paraffin, so the sphere
sits in wax, not air, and the contrast that drives scattering is n - n_m rather
than n - 1.

The standard reduction: a sphere of index ``n - ik`` in a real medium ``n_m``
scatters exactly like a sphere of relative index ``(n - ik) / n_m`` illuminated
at the in-medium wavenumber ``n_m * nu``. So every routine here is
``physics.qext_*`` evaluated at ``(n_m * nu, n / n_m, k / n_m)``. ``n_inf`` and
the Kramers-Kronig ``dn(nu)`` are unchanged -- they describe the sphere's own
material, not its surroundings.

`descatter/physics.py` is deliberately untouched (request 07, task 1): E1c's
and E1d's results must keep running on exactly the code that produced them.
"""

from __future__ import annotations

import numpy as np
import torch

from descatter import physics as ph

__all__ = [
    "qext_ada_medium",
    "qext_mie_medium",
    "q_mie_medium",
    "forward_medium",
    "WAX_N",
]

#: paraffin's real index, held constant (E1e Model). No measured mid-IR value
#: was found; see E1e's "Unknown: the index contrast".
WAX_N = 1.44


def _relative(nu, n, k, n_m: float):
    """(in-medium wavenumber, relative n, relative k)."""
    return n_m * nu, n / n_m, k / n_m


def qext_ada_medium(nu: torch.Tensor, a_um: float, n: torch.Tensor,
                    k: torch.Tensor, n_m: float = WAX_N) -> torch.Tensor:
    """van de Hulst ADA extinction for a sphere in a medium of index ``n_m``."""
    nu_in, n_rel, k_rel = _relative(nu, n, k, n_m)
    return ph.qext_ada(nu_in, a_um, n_rel, k_rel)


def q_mie_medium(nu, a_um: float, n, k, n_m: float = WAX_N):
    """(Q_ext, Q_sca) from exact Mie for a sphere in a medium of index ``n_m``.

    Q_sca is returned because E1e's unit test needs it: in the Rayleigh limit
    Q_sca goes as the squared contrast, so halving a small ``n_inf - n_m``
    must divide it by four.
    """
    import miepython

    nu_np = np.asarray(torch.as_tensor(nu).detach().cpu().numpy(), dtype=np.float64)
    n_np = np.asarray(torch.as_tensor(n).detach().cpu().numpy(), dtype=np.float64)
    k_np = np.asarray(torch.as_tensor(k).detach().cpu().numpy(), dtype=np.float64)
    nu_in, n_rel, k_rel = _relative(nu_np, n_np, k_np, n_m)
    x = 2.0 * np.pi * a_um * ph.UM_TO_CM * nu_in
    m = n_rel - 1j * k_rel                      # miepython's sign convention
    qext, qsca, _, _ = miepython.efficiencies_mx(m, x)
    return np.asarray(qext, dtype=np.float64), np.asarray(qsca, dtype=np.float64)


def qext_mie_medium(nu, a_um: float, n, k, n_m: float = WAX_N) -> np.ndarray:
    """Exact Mie extinction for a sphere in a medium of index ``n_m``."""
    return q_mie_medium(nu, a_um, n, k, n_m)[0]


def forward_medium(nu: torch.Tensor, theta: ph.Theta, n_m: float = WAX_N,
                   exact_mie: bool = False, dn_zero: bool = False,
                   pad_factor: float = 4.0) -> dict[str, torch.Tensor]:
    """`physics.forward` with the sphere embedded in a medium of index ``n_m``.

    ``dn_zero`` drops the Kramers-Kronig dispersion, leaving the index flat at
    ``theta.n_inf``. With ``theta.n_inf = n_m`` that gives E1e's ``A_abs``
    reference: the same chemistry with no index contrast, so what is left is
    absorption plus the little scattering that ``k`` alone still produces.
    """
    def k_of(w: torch.Tensor) -> torch.Tensor:
        return ph.tissue_k(w, theta.f_beta, theta.amplitude,
                           inert_f_beta=theta.inert_f_beta)

    k = k_of(nu)
    if dn_zero:
        n_idx = torch.full_like(k, float(theta.n_inf))
    else:
        n_idx = theta.n_inf + ph.kk_dn_extended(nu, k_of, extend_factor=pad_factor,
                                                pad_factor=1.0)

    if exact_mie:
        qext = torch.as_tensor(qext_mie_medium(nu, theta.a_um, n_idx, k, n_m),
                               dtype=ph.DTYPE)
    else:
        qext = qext_ada_medium(nu, theta.a_um, n_idx, k, n_m)

    a_app, valid = ph.apparent_absorbance(
        qext, theta.phi, theta.baseline_offset, theta.baseline_slope, nu)
    return {"k": k, "n": n_idx, "qext": qext, "A_app": a_app, "valid": valid,
            "n_m": n_m}
