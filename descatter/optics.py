"""The two microscopes: a Cassegrain FTIR and a refractive QCL.

Both see the same sphere. They differ in which directions light arrives from
and which directions are collected, in spectral resolution, and in noise.

**Where the numbers come from.** Ferguson et al. 2025 (Analyst 150:1741,
doi:10.1039/d5an00046g) measured one prostate cohort on both instruments:

- FTIR, Agilent Cary 620: 15x Cassegrain, NA 0.6, 5.5 um pixels, 5 cm-1;
- QCL, Bruker LUMOS II ILIM: 4x *refractive* objective, NA 0.6, 4.3 um pixels,
  2 cm-1 sampling, transmission.

So the outer NA is the SAME. What separates the views is the Cassegrain's
central obscuration (published for a Cary 620 as inner NA 0.34 of 0.62, i.e.
0.55; Berisha 2017) and the illumination.

**Assumed, not known:** the QCL's illumination NA. The paper describes a
patented coherence-reduction mechanism and gives no angle. Default 0.3 here is
a placeholder; `scripts/e4_information.py` treats it as uncertain.

**Not modelled:** residual laser coherence (fringes), absorption by the wax,
and neighbouring spheres.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
import torch

from descatter import aperture as ap
from descatter import mie_torch as mt
from descatter.medium import WAX_N
from descatter.physics import DTYPE, TRANSMITTANCE_FLOOR

__all__ = ["Geometry", "Instrument", "FTIR", "QCL", "observe", "to_absorbance", "kernel"]


def kernel(psi, ill: tuple[float, float], col: tuple[float, float],
           n_theta: int = 1001) -> np.ndarray:
    """P(direction at angle psi from a random illumination ray is collected).

    `aperture.kernel_analytic` with separate illumination and collection
    annuli (radians, in the medium). Midpoint nodes in cos(theta), which is
    uniform in solid angle and avoids the axis.
    """
    psi = np.atleast_1d(np.asarray(psi, dtype=float))
    lo, hi = np.cos(ill[1]), np.cos(ill[0])
    ct = lo + (hi - lo) * (np.arange(n_theta) + 0.5) / n_theta
    st = np.sqrt(1.0 - ct**2)
    a = ct[:, None] * np.cos(psi)
    b = np.maximum(st[:, None] * np.sin(psi), 1e-300)

    def frac_ge(c):
        return np.arccos(np.clip((c - a) / b, -1.0, 1.0)) / np.pi

    return (frac_ge(np.cos(col[1])) - frac_ge(np.cos(col[0]))).mean(0)


@dataclass(frozen=True)
class Geometry:
    """Illumination and collection annuli, as numerical apertures."""

    na_col: float
    na_ill: float
    eps_col: float = 0.0
    eps_ill: float = 0.0

    def angles(self, n_m: float):
        ill = (np.arcsin(self.eps_ill * self.na_ill / n_m), np.arcsin(self.na_ill / n_m))
        col = (np.arcsin(self.eps_col * self.na_col / n_m), np.arcsin(self.na_col / n_m))
        return ill, col

    def matrices(self, n_max: int = 48, n_m: float = WAX_N, n_mu: int = 4001):
        """``(G+, G-)`` for `mie_torch.q_collected`."""
        ill, col = self.angles(n_m)
        # K has square-root kinks where the annulus edges meet; psi = t^2
        # spacing is not needed because the grid is dense and built once.
        psi = np.linspace(0.0, min(np.pi, ill[1] + col[1]), n_mu)
        w = kernel(psi, ill, col) * np.sin(psi)
        w[0] *= 0.5
        w[-1] *= 0.5
        w *= psi[1] - psi[0]
        pi, tau = ap._pi_tau(np.cos(psi), n_max)
        gp = ((pi + tau) * w) @ (pi + tau).T
        gm = ((pi - tau) * w) @ (pi - tau).T
        return torch.as_tensor(gp, dtype=DTYPE), torch.as_tensor(gm, dtype=DTYPE)

    def mean_cos(self, n_m: float = WAX_N) -> float:
        """<cos theta> of the illumination; see `aperture` on why phi carries it."""
        ill, _ = self.angles(n_m)
        return float(0.5 * (np.cos(ill[0]) + np.cos(ill[1])))


@dataclass(frozen=True)
class Instrument:
    name: str
    geometry: Geometry
    fwhm_cm1: float          # spectral resolution, Gaussian line shape assumed

    def with_geometry(self, **kw) -> "Instrument":
        return replace(self, geometry=replace(self.geometry, **kw))


FTIR = Instrument("ftir", Geometry(na_col=0.60, na_ill=0.60, eps_col=0.55, eps_ill=0.55), 5.0)
QCL = Instrument("qcl", Geometry(na_col=0.60, na_ill=0.30), 4.0)


def _smooth(t: torch.Tensor, step: float, fwhm: float) -> torch.Tensor:
    """Instrument line shape, applied to transmittance (detectors add light,
    not absorbance). Reflective ends."""
    s = fwhm / 2.354820045 / step
    half = max(1, int(np.ceil(4 * s)))
    g = torch.arange(-half, half + 1, dtype=t.dtype, device=t.device)
    g = torch.exp(-0.5 * (g / s) ** 2)
    g = g / g.sum()
    flat = t.reshape(-1, 1, t.shape[-1])
    flat = torch.nn.functional.pad(flat, (half, half), mode="reflect")
    return torch.nn.functional.conv1d(flat, g[None, None]).reshape(t.shape)


def to_absorbance(q: torch.Tensor, phi_eff: torch.Tensor, step: float,
                  fwhm: float) -> torch.Tensor:
    """Apparent absorbance from the lost-light efficiency. Raises nothing for
    unphysical ``phi Q >= 1``: it returns nan there, so no caller can miss it."""
    t = 1.0 - phi_eff[..., None] * q
    t = torch.where((t > TRANSMITTANCE_FLOOR).all(-1, keepdim=True), t, torch.nan)
    return -torch.log10(_smooth(t, step, fwhm))


def observe(nu: torch.Tensor, a_um: torch.Tensor, n: torch.Tensor, k: torch.Tensor,
            phi: torch.Tensor, views, n_m: float = WAX_N):
    """Noise- and baseline-free absorbance of one sphere on several instruments.

    ``views`` is a list of ``(instrument, (G+, G-))``. ``n``, ``k`` are
    ``(..., W)``; ``a_um`` and ``phi`` are ``(...)``. The Mie series is
    evaluated once and shared, which is the point: the views may only differ
    through their optics. Returns ``(..., V, W)``.
    """
    m, x = mt.sphere_mx(nu, a_um[..., None], n, k, n_m)
    a, b = mt.mie_ab(m, x)
    q_ext, _ = mt.q_ext_sca(a, b, x)
    step = float((nu[-1] - nu[0]) / (len(nu) - 1))
    out = []
    for inst, (gp, gm) in views:
        q = q_ext - mt.q_collected(a, b, x, gp.to(x.device), gm.to(x.device))
        out.append(to_absorbance(q, phi / inst.geometry.mean_cos(n_m), step, inst.fwhm_cm1))
    return torch.stack(out, -2)
