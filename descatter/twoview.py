"""Two-microscope scatter model: one tissue state, two instruments (E4).

    FTIR spectrum --\\                                    /-- FTIR optics --> FTIR'
                      Transformer --> tissue state --> Mie
    QCL spectrum  --/      ^        (one, shared)         \\-- QCL optics ---> QCL'
                           |
                 optics (obscuration, laser angle): one value per instrument,
                 never one per spectrum

The network guesses the tissue state and how sure it is. The right half is
frozen physics (`mie_torch`, `optics`) with no trainable weights, so the state
has to explain both spectra through the same sphere. The optics are two global
numbers, because scripts/e4_matching.py shows most of the benefit is lost if
every spectrum may choose its own.

ASSUMED, pending the ideation run's specification: the state below, the
architecture, and the loss weights. Its size target (about 4.2 M) is matched.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import torch
from scipy.interpolate import CubicSpline
from torch import nn

from descatter import mie_torch as mt
from descatter import optics as op
from descatter import physics as ph
from descatter.medium import WAX_N

N_MAX = 32
OSC = ph.oscillator_table(0.1)
N_BANDS = len(OSC)
#: state layout: ln a, contrast, ln phi, ln(phi_qcl/phi_ftir), ln band heights,
#: then (offset, slope) for FTIR and for QCL
N_STATE = 4 + N_BANDS + 4
I_BANDS = slice(4, 4 + N_BANDS)
#: (mean, SD) used both to draw simulations and to scale the network's output
PRIOR_MEAN = torch.tensor([math.log(2.8), 0.02, math.log(0.12), 0.0] + [0.0] * (N_BANDS + 4),
                          dtype=ph.DTYPE)
PRIOR_SD = torch.tensor([0.40, 0.04, 0.35, 0.10] + [0.30] * N_BANDS + [0.02] * 4, dtype=ph.DTYPE)
OPTICS_RANGE = torch.tensor([[0.30, 0.70], [0.10, 0.60]], dtype=ph.DTYPE)  # eps, laser NA
SNR = ph.TISSUE_SNR


class TwoViewPhysics(nn.Module):
    """Tissue state + optics -> noise-free FTIR and QCL absorbance. No weights."""

    def __init__(self, nu: torch.Tensor):
        super().__init__()
        ext, self.pad = ph.extended_wavenumber_grid(nu)
        cols = torch.tensor([o[:3] for o in OSC], dtype=ph.DTYPE)
        # k and its Kramers-Kronig partner are linear in the band heights
        one = torch.eye(N_BANDS, dtype=ph.DTYPE) * cols[:, 2]
        k = ph.lorentz_k(ext, cols[:, 0].expand(N_BANDS, -1), cols[:, 1].expand(N_BANDS, -1), one)
        crop = slice(self.pad, self.pad + len(nu))
        self.register_buffer("k_basis", k[:, crop])
        self.register_buffer("dn_basis", ph.kk_dn(k, 1.0)[:, crop])
        self.register_buffer("nu", nu)
        self.register_buffer("lin", (nu - nu.mean()) / 1000.0)
        self.step = float(nu[1] - nu[0])
        self.h = 0.01
        self.lo = 0.05
        knots = np.arange(self.lo, 0.901, self.h)
        for name in ("ftir", "qcl"):
            rows = []
            for v in knots:
                g = (op.FTIR.with_geometry(eps_col=v, eps_ill=v) if name == "ftir"
                     else op.QCL.with_geometry(na_ill=v)).geometry
                gp, gm = g.matrices(N_MAX, n_mu=1501)
                rows.append(np.r_[gp.numpy().ravel(), gm.numpy().ravel(), g.mean_cos()])
            c = CubicSpline(knots, np.stack(rows)).c          # (4, intervals, features)
            self.register_buffer(f"c_{name}", torch.as_tensor(c.transpose(1, 0, 2).copy()))

    def _geometry(self, name: str, v: torch.Tensor):
        c = getattr(self, f"c_{name}")
        i = ((v.detach() - self.lo) / self.h).floor().long().clamp(0, len(c) - 1)
        d = (v - self.lo - i * self.h)[:, None]
        r = c[i]
        flat = ((r[:, 0] * d + r[:, 1]) * d + r[:, 2]) * d + r[:, 3]
        g = flat[:, :-1].reshape(-1, 2, N_MAX, N_MAX)
        return g[:, 0], g[:, 1], flat[:, -1]

    def _lost(self, ln_a, n, k, optics):
        """Light lost per unit cross-section, for each instrument."""
        m, x = mt.sphere_mx(self.nu, ln_a[:, None].exp(), n, k, WAX_N)
        # only as many terms as the largest sphere in the batch needs
        a, b = mt.mie_ab(m, x, min(N_MAX, mt.n_terms(float(x.detach().max()))))
        q_ext, _ = mt.q_ext_sca(a, b, x)
        geo = [self._geometry(name, optics[:, v]) for v, name in enumerate(("ftir", "qcl"))]
        return (torch.stack([q_ext - mt.q_collected(a, b, x, gp, gm) for gp, gm, _ in geo], 1),
                torch.stack([cos for *_, cos in geo], 1))

    def forward(self, state: torch.Tensor, optics: torch.Tensor,
                spread: float = 0.0) -> torch.Tensor:
        """``state`` (B, N_STATE), ``optics`` (B, 2) -> absorbance (B, 2, W).

        ``spread`` gives the spheres a Gaussian size distribution of that
        relative SD around the state's radius (stress test only). Unphysical
        states (more light removed than arrives) come back as nan.
        """
        state, optics = state.to(ph.DTYPE), optics.to(ph.DTYPE)
        h = state[:, I_BANDS].exp()
        k, n = h @ self.k_basis, WAX_N + state[:, 1:2] + h @ self.dn_basis
        if spread:
            t, w = np.polynomial.hermite_e.hermegauss(9)
            r = 1.0 + spread * t
            w = w * r**2 / (w * r**2).sum()          # spheres block light as a^2
            parts = [self._lost(state[:, 0] + math.log(ri), n, k, optics) for ri in r]
            q, cos = sum(wi * q for wi, (q, _) in zip(w, parts)), parts[0][1]
        else:
            q, cos = self._lost(state[:, 0], n, k, optics)
        out = []
        for v, inst in enumerate((op.FTIR, op.QCL)):
            phi = (state[:, 2] + v * state[:, 3]).exp()
            y = op.to_absorbance(q[:, v], phi / cos[:, v], self.step, inst.fwhm_cm1)
            base = state[:, 4 + N_BANDS + 2 * v:][:, :2]
            out.append(y + base[:, :1] + base[:, 1:] * self.lin)
        return torch.stack(out, 1)


#: what the second spectrum is, in each arm of Stage A
ARMS = ("two", "twice", "shuffled")


@dataclass(frozen=True)
class Stress:
    """Things the training simulations leave out. Test data only."""

    spread: float = 0.0        # relative SD of the sphere radius, both instruments
    fringe: float = 0.0        # peak fractional ripple on the QCL's transmitted light
    neighbour: float = 1.0     # correlation of the QCL pixel's tissue with the FTIR pixel's


@torch.no_grad()
def simulate(phys: TwoViewPhysics, n: int, gen: torch.Generator, arm: str = "two",
             stress: Stress = Stress()):
    """Draw tissue states and optics from the prior and add noise.

    ``arm`` sets the second spectrum: "two" is the QCL, "twice" a second FTIR
    exposure (same light, no new optics), "shuffled" the QCL spectrum of
    another tissue state (must not help). The random draws are the same in
    every arm, so arms can be compared spectrum by spectrum.
    """
    if arm not in ARMS:
        raise ValueError(arm)
    dev = phys.nu.device
    mean, sd, r = PRIOR_MEAN.to(dev), PRIOR_SD.to(dev), OPTICS_RANGE.to(dev)
    amide = (phys.nu > 1600) & (phys.nu < 1700)

    def normal(*shape):
        return torch.randn(*shape, dtype=ph.DTYPE, generator=gen, device=dev)

    def uniform(*shape):
        return torch.rand(*shape, dtype=ph.DTYPE, generator=gen, device=dev)

    keep = {k: [] for k in ("y", "sigma", "state", "optics")}
    have = 0
    while have < n:
        # a top-up after rejections is small, but never so small that shuffling
        # could hand a spectrum back to its own tissue
        b = n if have == 0 else max(64, 2 * (n - have))
        z = normal(b, N_STATE).clamp(-2.5, 2.5)
        s = mean + sd * z
        o = r[:, 0] + (r[:, 1] - r[:, 0]) * uniform(b, 2)
        y = phys(s, o, stress.spread)
        if stress.neighbour < 1.0:
            c = stress.neighbour
            z2 = c * z + math.sqrt(1 - c**2) * normal(b, N_STATE).clamp(-2.5, 2.5)
            z2[:, 3], z2[:, -4:] = z[:, 3], z[:, -4:]     # the instrument, not the tissue
            y = torch.stack([y[:, 0], phys(mean + sd * z2, o, stress.spread)[:, 1]], 1)
        if stress.fringe:
            u = uniform(b, 2, 1)
            period = 20.0 * 35.0 ** u[:, 0]               # 20 to 700 cm-1, log-uniform
            wave = torch.cos(2 * math.pi * (phys.nu / period + u[:, 1]))
            y = torch.stack([y[:, 0], y[:, 1] - torch.log10(1 + stress.fringe * wave)], 1)
        ok = y.isfinite().all(-1).all(-1)
        s, o, y = s[ok], o[ok], y[ok]
        if arm == "twice":
            y = y[:, :1].expand(-1, 2, -1)
        elif arm == "shuffled":                           # neighbours in a random order
            y = torch.stack([y[:, 0], y[:, 1].roll(1, 0)], 1)
            o = torch.stack([o[:, 0], o[:, 1].roll(1, 0)], 1)
        flat = y - y.min(-1, keepdim=True).values
        sigma = flat[..., amide].max(-1).values / SNR
        y = y + sigma[..., None] * normal(*y.shape)
        for k, v in zip(keep, (y, sigma, s, o)):
            keep[k].append(v)
        have += len(y)
    return {k: torch.cat(v)[:n] for k, v in keep.items()}


@dataclass
class Config:
    d_model: int = 256
    layers: int = 6
    heads: int = 8
    d_ff: int = 640
    patch: int = 7
    dropout: float = 0.0
    n_pc: int = 60
    pc_tokens: int = 4


class TwoViewNet(nn.Module):
    """Both spectra -> mean and SD of every state entry, in prior units."""

    def __init__(self, nu: torch.Tensor, cfg: Config = Config()):
        super().__init__()
        self.cfg = cfg
        w = len(nu) // cfg.patch * cfg.patch
        self.w, tokens = w, w // cfg.patch
        self.register_buffer("wax", ((nu >= 1340) & (nu <= 1490))[:w])
        self.register_buffer("amide", ((nu > 1600) & (nu < 1700))[:w])
        d = cfg.d_model
        self.embed = nn.ModuleList(nn.Linear(2 * cfg.patch, d) for _ in range(2))
        self.pos = nn.Parameter(torch.randn(tokens, d) * 0.02)
        self.view = nn.Parameter(torch.randn(2, d) * 0.02)
        self.level = nn.Linear(4, d)      # mean and log-scale removed from each view
        self.optics = nn.Linear(2, d)
        self.register_buffer("pc_mean", torch.zeros(2 * int((~self.wax).sum()), dtype=ph.DTYPE))
        self.register_buffer("pc_axes", torch.zeros(2 * int((~self.wax).sum()), cfg.n_pc,
                                                    dtype=ph.DTYPE))
        self.register_buffer("pc_sd", torch.ones(cfg.n_pc, dtype=ph.DTYPE))
        self.pc = nn.Sequential(nn.Linear(2 * cfg.n_pc, 2 * d), nn.GELU(),
                                nn.Linear(2 * d, cfg.pc_tokens * d))
        self.query = nn.Parameter(torch.randn(1, 1, d) * 0.02)
        layer = nn.TransformerEncoderLayer(d, cfg.heads, cfg.d_ff, cfg.dropout, "gelu",
                                           batch_first=True, norm_first=True)
        self.encoder = nn.TransformerEncoder(layer, cfg.layers, nn.LayerNorm(d),
                                             enable_nested_tensor=False)
        self.head = nn.Linear(d, 2 * N_STATE)
        nn.init.zeros_(self.head.weight)
        nn.init.zeros_(self.head.bias)

    def _in_noise_units(self, y):
        """Both spectra over the FTIR noise SD, wax channels removed, flattened."""
        flat = y[:, 0] - y[:, 0].min(-1, keepdim=True).values
        sigma = flat[:, self.amide].max(-1).values / SNR
        return (y[..., ~self.wax] / sigma[:, None, None]).flatten(1)

    @torch.no_grad()
    def fit_components(self, y: torch.Tensor):
        """Set the principal axes from simulated spectra. Call once, before training.

        Radius shows up at a few noise SDs under absorption hundreds of SDs
        tall. Fed plain normalised spectra the network barely beat guessing;
        with components in noise units it learned the radius at once.
        """
        x = self._in_noise_units(y[..., : self.w])
        self.pc_mean.copy_(x.mean(0))
        _, sv, vt = torch.linalg.svd(x - self.pc_mean, full_matrices=False)
        self.pc_axes.copy_(vt[: self.cfg.n_pc].T)
        self.pc_sd.copy_(sv[: self.cfg.n_pc] / len(x) ** 0.5)

    def forward(self, y: torch.Tensor, optics: torch.Tensor):
        c = (self._in_noise_units(y[..., : self.w]) - self.pc_mean) @ self.pc_axes
        c = self.pc(torch.cat([torch.asinh(c), c / self.pc_sd], -1).float())
        y = y[..., : self.w].masked_fill(self.wax, 0.0)     # wax never reaches the network
        keep = ~self.wax
        mu = y.sum(-1, keepdim=True) / keep.sum()
        sd = (((y - mu) ** 2 * keep).sum(-1, keepdim=True) / keep.sum()).sqrt()
        z = ((y - mu) / sd).masked_fill(self.wax, 0.0).float()
        flag = keep.float().expand_as(z)
        p = self.cfg.patch
        tok = [self.embed[v](torch.cat([z[:, v].unflatten(-1, (-1, p)),
                                        flag[:, v].unflatten(-1, (-1, p))], -1))
               + self.pos + self.view[v] for v in range(2)]
        lev = self.level(torch.cat([10 * mu[..., 0], sd[..., 0].log() + 3.0], -1).float())
        r = OPTICS_RANGE.to(y.device)
        opt = self.optics(((optics - r[:, 0]) / (r[:, 1] - r[:, 0]) * 2 - 1).float())
        q = self.query.expand(len(y), -1, -1)
        h = self.encoder(torch.cat([q, lev[:, None], opt[:, None],
                                    c.unflatten(-1, (self.cfg.pc_tokens, -1)), *tok], 1))[:, 0]
        mean, raw = self.head(h).chunk(2, -1)
        return mean, raw.clamp(-7.0, 2.0)                   # log SD


def to_state(mean: torch.Tensor) -> torch.Tensor:
    return PRIOR_MEAN.to(mean.device) + PRIOR_SD.to(mean.device) * mean.to(ph.DTYPE)


def state_loss(mean, log_sd, state):
    """Gaussian negative log-likelihood of the simulated truth, in prior units."""
    z = ((state - PRIOR_MEAN.to(state.device)) / PRIOR_SD.to(state.device)).float()
    return (0.5 * ((z - mean) / log_sd.exp()) ** 2 + log_sd).mean()


def rebuild_loss(phys, mean, optics, y, sigma, wax, arm: str = "two", scale: float = 10.0):
    """Do the spectra come back out of the physics? Needs no truth, so it is
    the only loss available on real tissue. log(1 + r^2) keeps early, far-off
    guesses from dominating; ``scale`` sets how many noise SDs count as far.
    "twice" compares both exposures with the FTIR optics; "shuffled" can only
    ask for the FTIR spectrum, since the other one is of different tissue."""
    pred = phys(to_state(mean), optics)
    good = pred.isfinite().all(-1).all(-1)
    if arm == "twice":
        pred = pred[:, :1].expand(-1, 2, -1)
    r = ((pred - y) / sigma[..., None] / scale)[good][..., ~wax]
    if arm == "shuffled":
        r = r[:, :1]
    return torch.log1p(r**2).mean().float(), good.float().mean()
