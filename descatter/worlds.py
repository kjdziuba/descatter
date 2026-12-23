"""P3 worlds: the base simulator S0, and S0 with one known error dialled in.

docs/EXPERIMENTS.md, "P3". S0 is E1e Part E's matched model (one homogeneous sphere
in wax, exact Mie, annular optics G1 = NA 0.5, eps 0.5) with every spectrum's
chemistry, size and baseline free. A *world* is S0 plus one error of a given
family and level. Labels exist only because the worlds are simulated.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import torch

from descatter import aperture as ap
from descatter import fastmie as fm
from descatter import physics as ph

D = torch.float64
N_M = 1.44
NA0, EPS0 = 0.50, 0.50
WAX_CUT = (1340.0, 1490.0)
N_FIXED = len(ph.FIXED_BANDS)
#: per-spectrum latents of S0, in column order
LATENTS = ("f_beta", "a_um", "phi", "amplitude", "delta", "offset", "slope",
           *[f"band_{int(b[0])}" for b in ph.FIXED_BANDS])
LO = torch.tensor([0.0, 1.0, 0.03, 0.4, 0.0, -0.1, -0.1] + [-0.6] * N_FIXED, dtype=D)
HI = torch.tensor([1.0, 6.0, 0.30, 1.7, 0.12, 0.1, 0.1] + [0.6] * N_FIXED, dtype=D)


def grid() -> torch.Tensor:
    """Every second E1 channel (3.86 cm^-1), without the wax window."""
    nu = ph.wavenumber_grid()[::2]
    return nu[(nu < WAX_CUT[0]) | (nu > WAX_CUT[1])]


NU = grid()
SIGMA = ph.sigma_for_radius(3.5)

#: family -> what level 1 means. Signed families use both directions.
FAMILIES = {
    "size_spread": "relative radius SD 0.30 within each pixel",
    "obscuration": "eps off by +-0.20",
    "aperture_na": "NA off by +-0.12",
    "core_shell": "core index +0.06, core radius 0.65 of the sphere",
    "wax_index": "wax index off by +-0.04 (near-symmetric, so close to harmless)",
    "band_shift": "both Amide I lineshapes moved by +-8 cm^-1",
    "stray_light": "10 % of the light bypasses the sample",
    "fringe": "etalon fringe, 10 sigma, period 200 cm^-1, random phase per slide",
}
SIGNED = ("obscuration", "aperture_na", "wax_index", "band_shift")


@dataclass(frozen=True)
class World:
    family: str = "none"
    level: float = 0.0          # 0..1
    sign: int = 1
    phase: float = 0.0


@lru_cache(maxsize=256)
def _kernel(na: float, eps: float) -> fm.CollectionKernel:
    pre = ap.AperturePrecompute(*ap.annulus_angles(na, eps, N_M), n_mu=401, n_max=40)
    return fm.CollectionKernel(pre)


def sample_latents(n_bags: int, bag: int, rng: np.random.Generator) -> torch.Tensor:
    """(n_bags, bag, latents). Spectra in a bag share a slide-level composition."""
    def two(lo, hi, spread, clip):
        mu = rng.uniform(lo, hi, (n_bags, 1))
        return np.clip(mu + spread * rng.standard_normal((n_bags, bag)), *clip)

    cols = [two(0.0, 1.0, 0.2, (0, 1)), two(1.5, 5.0, 0.5, (1, 6)),
            two(0.08, 0.25, 0.03, (0.03, 0.30)), two(0.7, 1.4, 0.12, (0.4, 1.7)),
            two(0.02, 0.10, 0.008, (0, 0.12)), two(-0.05, 0.05, 0.02, (-0.1, 0.1)),
            two(-0.05, 0.05, 0.02, (-0.1, 0.1))]
    cols += [two(-0.25, 0.25, 0.1, (-0.6, 0.6)) for _ in range(N_FIXED)]
    return torch.tensor(np.stack(cols, -1), dtype=D)


def _nk(th: torch.Tensor, shift: float):
    """n - n_inf and k on NU from the bands, with the analytic Kramers-Kronig pair."""
    c = torch.tensor([b[0] for b in ph.FIXED_BANDS]
                     + [ph.ALPHA_BAND[0] + shift, ph.BETA_MAJOR[0] + shift,
                        ph.BETA_MINOR[0] + shift], dtype=D)
    w = torch.tensor([b[1] for b in ph.FIXED_BANDS]
                     + [ph.ALPHA_BAND[1], ph.BETA_MAJOR[1], ph.BETA_MINOR[1]], dtype=D)
    p0 = torch.tensor([b[2] for b in ph.FIXED_BANDS], dtype=D)
    fb, s = th[:, :1], ph.AMIDE_I_PEAK_K * ph.BETA_SCALE
    peaks = torch.cat([p0 * torch.exp(th[:, 7:]), (1 - fb) * ph.AMIDE_I_PEAK_K,
                       fb * s, fb * s * ph.BETA_MINOR_RATIO], 1) * th[:, 3:4]
    g = w[:, None] / 2
    d = c[:, None] - NU
    den = d**2 + g**2
    return peaks @ (g * d / den), peaks @ (g**2 / den)


def render(th: torch.Tensor, world: World = World(), chunk: int = 1024) -> torch.Tensor:
    """Noise-free apparent absorbance, (n, channels), for latents (n, L)."""
    if th.shape[0] > chunk:
        return torch.cat([render(t, world, chunk) for t in th.split(chunk)])
    f, u, sg = world.family, world.level, world.sign
    dn, k = _nk(th, 8.0 * u * sg if f == "band_shift" else 0.0)
    n_m = N_M + (0.04 * u * sg if f == "wax_index" else 0.0)
    ker = _kernel(NA0 + (0.12 * u * sg if f == "aperture_na" else 0.0),
                  EPS0 + (0.20 * u * sg if f == "obscuration" else 0.0))
    n = N_M + th[:, 4:5] + dn
    m = torch.complex(n, -k).reshape(-1) / n_m
    x = (2 * torch.pi * ph.UM_TO_CM * n_m * th[:, 1:2] * NU).reshape(-1)
    if f == "size_spread" and u > 0:
        t, w = np.polynomial.legendre.leggauss(9)
        r = 1.0 + 0.30 * u * 2.5 * t
        w = w * np.exp(-0.5 * (2.5 * t) ** 2) * r**2 * (r > 0.1)
        w = w / w.sum()
        q = sum(float(wi) * fm.q_app(x * float(ri), m, ker)
                for ri, wi in zip(r, w) if wi > 0)
    elif f == "core_shell" and u > 0:
        q = fm.q_app(x, m, ker, m + 0.06 * u / n_m, 0.65)
    else:
        q = fm.q_app(x, m, ker)
    trans = (1 - th[:, 2:3] / ker.mean_cos * q.reshape(th.shape[0], -1)).clamp_min(1e-4)
    if f == "stray_light":
        trans = (trans + 0.1 * u) / (1 + 0.1 * u)
    y = -torch.log10(trans) + th[:, 5:6] + th[:, 6:7] * (NU - NU.mean()) / 1000.0
    if f == "fringe":
        y = y + 10 * SIGMA * u * torch.sin(2 * torch.pi * NU / 200.0 + world.phase)
    return y


def observe(th, world: World = World(), rng: np.random.Generator | None = None):
    """`render` plus tissue-level noise, float32."""
    y = render(th, world)
    if rng is not None:
        y = y + SIGMA * torch.tensor(rng.standard_normal(tuple(y.shape)))
    return y.float()


def random_world(family: str, rng: np.random.Generator, levels: int = 10) -> World:
    """A world from ``family`` at a level in {1/levels, ..., 1}."""
    if family == "none":
        return World()
    sign = int(rng.choice([-1, 1])) if family in SIGNED else 1
    return World(family, float(rng.integers(1, levels + 1)) / levels, sign,
                 float(rng.uniform(0, 2 * np.pi)) if family == "fringe" else 0.0)
