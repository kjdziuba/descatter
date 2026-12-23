"""P3 networks: the S0-trained corrector and the label-free error meter.

docs/EXPERIMENTS.md, "P3".

Corrector: spectrum -> S0's latents, refined twice from the residual y - S0(theta).
It only ever sees S0, so on any other world its errors are simulator error.

Meter: a bag of unlabelled spectra -> log2(RMSE of the corrector's f_beta on that
bag / its RMSE on S0). Each spectrum becomes one token made of what is available
without labels: the residual, the spectrum, the estimate and its claimed variance.
"""

from __future__ import annotations

import torch
from torch import nn

from descatter import worlds as wd

L = len(wd.LATENTS)
CH = len(wd.NU)


def to_unit(th):
    return ((th - wd.LO.to(th)) / (wd.HI - wd.LO).to(th)).float()


def from_unit(z):
    z = z.double().clamp(0, 1)
    return wd.LO.to(z) + z * (wd.HI - wd.LO).to(z)


def squash_residual(r):
    """Residual in noise units, log-compressed: 1 sigma and 100 sigma both visible."""
    return torch.asinh(r / wd.SIGMA).float()


class _Res(nn.Module):
    def __init__(self, d):
        super().__init__()
        self.f = nn.Sequential(nn.LayerNorm(d), nn.Linear(d, d), nn.GELU(), nn.Linear(d, d))

    def forward(self, h):
        return h + self.f(h)


class Stage(nn.Module):
    """Stage 0 maps the spectrum to latents; later stages correct the estimate."""

    def __init__(self, refine: bool, d: int = 512, depth: int = 3):
        super().__init__()
        self.refine = refine
        self.register_buffer("mu", torch.zeros(CH))
        self.register_buffer("sd", torch.ones(CH))
        self.inp = nn.Linear(CH + (CH + L if refine else 0), d)
        self.body = nn.Sequential(*[_Res(d) for _ in range(depth)], nn.LayerNorm(d), nn.GELU())
        self.out = nn.Linear(d, 2 * L)
        nn.init.zeros_(self.out.weight)
        nn.init.zeros_(self.out.bias)

    def forward(self, y, z=None, r=None):
        h = (y.float() - self.mu) / self.sd
        if self.refine:
            h = torch.cat([h, squash_residual(r), 2 * z - 1], -1)
        m, lv = self.out(self.body(self.inp(h))).chunk(2, -1)
        return (z + 0.1 * m if self.refine else 0.5 + m), (lv - 4).clamp(-14, 2)


def gaussian_nll(m, lv, t):
    return 0.5 * (lv + (t - m) ** 2 * torch.exp(-lv)).mean()


@torch.no_grad()
def correct(stages, y, render=wd.render):
    """Run the corrector. Returns unit latents, log-variance and y - S0(estimate)."""
    z, lv = stages[0](y)
    r = y.double() - render(from_unit(z))
    for s in stages[1:]:
        z, lv = s(y, z.clamp(0, 1), r)
        r = y.double() - render(from_unit(z))
    return z.clamp(0, 1), lv, r.float()


def tokens(y, z, lv, r, mu, sd):
    """Per-spectrum, label-free features shared by the meter and the baselines."""
    return torch.cat([squash_residual(r), (y - mu) / sd, 2 * z - 1, lv / 4 + 1], -1)


N_FEAT = 2 * CH + 2 * L


class ErrorMeter(nn.Module):
    """Set Transformer over a bag; order-invariant, about 2.7 M parameters."""

    def __init__(self, d: int = 256, layers: int = 4, ff: int = 640, heads: int = 8,
                 drop: float = 0.1):
        super().__init__()
        self.emb = nn.Sequential(nn.Linear(N_FEAT, 384), nn.GELU(), nn.Linear(384, d))
        self.cls = nn.Parameter(torch.zeros(1, 1, d))
        enc = nn.TransformerEncoderLayer(d, heads, ff, drop, "gelu", batch_first=True,
                                         norm_first=True)
        self.enc = nn.TransformerEncoder(enc, layers, enable_nested_tensor=False)
        self.bag = nn.Sequential(nn.LayerNorm(d), nn.Linear(d, 2))
        self.tok = nn.Sequential(nn.LayerNorm(d), nn.Linear(d, 1))

    def forward(self, x):
        h = self.enc(torch.cat([self.cls.expand(len(x), -1, -1), self.emb(x)], 1))
        m, lv = self.bag(h[:, 0]).unbind(-1)
        return m, lv.clamp(-6, 4), self.tok(h[:, 1:])[..., 0]


class SummaryMLP(nn.Module):
    """Baseline B4: the same tokens, reduced to their bag mean and SD."""

    def __init__(self, d: int = 256, drop: float = 0.1):
        super().__init__()
        self.f = nn.Sequential(nn.LayerNorm(2 * N_FEAT), nn.Linear(2 * N_FEAT, d), nn.GELU(),
                               nn.Dropout(drop), nn.Linear(d, d), nn.GELU(), nn.Linear(d, 2))

    def forward(self, x):
        m, lv = self.f(torch.cat([x.mean(1), x.std(1)], -1)).unbind(-1)
        return m, lv.clamp(-6, 4), None


def n_params(m):
    return sum(p.numel() for p in m.parameters())


def fit_meter(model, x, t, e_tok, epochs: int, seed: int, lr: float = 3e-4, bs: int = 32,
              tok_weight: float = 0.3):
    """Train on bags ``x`` with bag targets ``t`` and per-spectrum |error| targets."""
    torch.manual_seed(seed)
    opt = torch.optim.AdamW(model.parameters(), lr, weight_decay=0.02)
    steps = epochs * (len(x) // bs)
    sch = torch.optim.lr_scheduler.OneCycleLR(opt, lr, total_steps=steps, pct_start=0.1)
    model.train()
    for _ in range(epochs):
        for i in torch.randperm(len(x))[: len(x) // bs * bs].view(-1, bs):
            m, lv, tok = model(x[i])
            loss = gaussian_nll(m, lv, t[i])
            if tok is not None:
                loss = loss + tok_weight * nn.functional.smooth_l1_loss(tok, e_tok[i])
            opt.zero_grad()
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            sch.step()
    return model.eval()


@torch.no_grad()
def predict(model, x, bs: int = 128):
    out = [model(b)[:2] for b in x.split(bs)]
    return torch.cat([o[0] for o in out]), torch.cat([o[1] for o in out])


def isotonic(score, t):
    """Pool-adjacent-violators: a monotone map from a scalar score to the target."""
    o = torch.argsort(score)
    s, y = score[o].double(), t[o].double()
    blocks: list[list[float]] = []
    for v in y.tolist():
        blocks.append([v, 1])
        while len(blocks) > 1 and blocks[-2][0] >= blocks[-1][0]:
            b = blocks.pop()
            a = blocks[-1]
            a[0] = (a[0] * a[1] + b[0] * b[1]) / (a[1] + b[1])
            a[1] += b[1]
    fit = torch.cat([torch.full((int(n),), v, dtype=torch.float64) for v, n in blocks])

    def f(q):
        j = torch.searchsorted(s, q.double()).clamp(1, len(s) - 1)
        w = ((q.double() - s[j - 1]) / (s[j] - s[j - 1]).clamp_min(1e-12)).clamp(0, 1)
        return (fit[j - 1] + w * (fit[j] - fit[j - 1])).float()
    return f


def spearman(a, b):
    ra, rb = (torch.argsort(torch.argsort(v)).double() for v in (a, b))
    return float(torch.corrcoef(torch.stack([ra, rb]))[0, 1])
