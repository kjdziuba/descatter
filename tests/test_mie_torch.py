"""Differentiable Mie against miepython, and the microscope matrices against
the validated aperture code."""

from __future__ import annotations

import miepython
import numpy as np
import pytest
import torch

from descatter import aperture as ap
from descatter import medium as md
from descatter import mie_torch as mt
from descatter import optics as op
from descatter import physics as ph

NU = ph.wavenumber_grid()[::8]


def _nk(contrast=0.06):
    def kf(w):
        return ph.tissue_k(w, 0.1, 1.0)
    return md.WAX_N + contrast + ph.kk_dn_extended(NU, kf), kf(NU)


def _ab(a_um, n, k, n_m):
    m, x = mt.sphere_mx(NU, torch.tensor(a_um, dtype=ph.DTYPE), n, k, n_m)
    return (*mt.mie_ab(m, x), m, x)


@pytest.mark.parametrize("n_m,contrast", [(1.44, 0.06), (1.44, -0.04), (1.0, 0.40)])
@pytest.mark.parametrize("a_um", [0.3, 1.0, 3.5, 8.0, 12.0])
def test_efficiencies_match_miepython(a_um, n_m, contrast):
    n, k = _nk()
    n = n - md.WAX_N - 0.06 + n_m + contrast
    a, b, m, x = _ab(a_um, n, k, n_m)
    qe, qs = mt.q_ext_sca(a, b, x)
    re, rs, _, _ = miepython.efficiencies_mx(m.numpy(), x.numpy())
    np.testing.assert_allclose(qe.numpy(), re, rtol=1e-6)
    np.testing.assert_allclose(qs.numpy(), rs, rtol=1e-6)


def test_small_sphere_is_stable_when_batched_with_a_large_one():
    n, k = _nk()
    alone = mt.q_ext_sca(*_ab(0.3, n, k, 1.44)[:2], _ab(0.3, n, k, 1.44)[3])[0]
    m, x = mt.sphere_mx(NU, torch.tensor([[0.3], [12.0]], dtype=ph.DTYPE), n, k, 1.44)
    both = mt.q_ext_sca(*mt.mie_ab(m, x), x)[0]
    assert torch.allclose(both[0], alone, rtol=1e-9)


def test_gradients():
    n, k = _nk()
    sel = slice(None, None, 20)

    def f(a_um, n_, k_):
        m, x = mt.sphere_mx(NU[sel], a_um, n_, k_, 1.44)
        a, b = mt.mie_ab(m, x, n_max=30)
        g = op.FTIR.geometry.matrices(30, n_mu=201)
        return mt.q_ext_sca(a, b, x)[0] - mt.q_collected(a, b, x, *g)

    args = [torch.tensor(3.5, dtype=ph.DTYPE), n[sel].clone(), k[sel].clone()]
    assert torch.autograd.gradcheck(f, [t.requires_grad_() for t in args])


@pytest.mark.parametrize("a_um", [1.0, 3.5, 8.0])
def test_annulus_matches_validated_aperture_code(a_um):
    n, k = _nk()
    ti, to = ap.annulus_angles(0.62, 0.30, md.WAX_N)
    a, b, m, x = _ab(a_um, n, k, md.WAX_N)
    ref = ap.q_coll_fast(m.numpy(), x.numpy(), ap.AperturePrecompute(ti, to, n_mu=6401))
    g = op.Geometry(0.62, 0.62, 0.30, 0.30).matrices()
    np.testing.assert_allclose(mt.q_collected(a, b, x, *g).numpy(), ref, rtol=2e-4)


def test_kernel_matches_monte_carlo_with_unequal_annuli():
    """Independent of the quadrature: sample rays and count."""
    ill, col = op.QCL.with_geometry(eps_col=0.2).geometry.angles(md.WAX_N)
    rng = np.random.default_rng(0)
    N = 400_000
    ci = rng.uniform(np.cos(ill[1]), np.cos(ill[0]), N)
    az = rng.uniform(0, 2 * np.pi, N)
    for psi in (0.05, 0.2, 0.4, 0.55):
        cs = ci * np.cos(psi) + np.sqrt(1 - ci**2) * np.sin(psi) * np.cos(az)
        p = np.mean((cs <= np.cos(col[0])) & (cs >= np.cos(col[1])))
        k = op.kernel([psi], ill, col)[0]
        assert abs(k - p) <= 4 * np.sqrt(max(p * (1 - p), 1e-6) / N) + 1e-3


def test_full_sphere_collection_returns_q_sca():
    n, k = _nk()
    a, b, m, x = _ab(3.5, n, k, md.WAX_N)
    psi = np.linspace(0, np.pi, 8001)
    pi, tau = ap._pi_tau(np.cos(psi), 48)
    w = np.sin(psi) * (psi[1] - psi[0])
    g = [torch.as_tensor(((pi + s * tau) * w) @ (pi + s * tau).T) for s in (1, -1)]
    np.testing.assert_allclose(mt.q_collected(a, b, x, *g), mt.q_ext_sca(a, b, x)[1], rtol=1e-6)


def test_identical_instruments_give_identical_views():
    """Negative control: the views may differ only through their optics."""
    n, k = _nk()
    g = op.FTIR.geometry.matrices()
    one = torch.tensor([3.5], dtype=ph.DTYPE)
    A = op.observe(NU, one, n[None], k[None], one * 0 + 0.2, [(op.FTIR, g), (op.FTIR, g)])
    assert A.isfinite().all() and torch.equal(A[:, 0], A[:, 1])
    A = op.observe(NU, one, n[None], k[None], one * 0 + 0.2,
                   [(op.FTIR, g), (op.QCL, op.QCL.geometry.matrices())])
    assert (A[:, 0] - A[:, 1]).abs().max() > 1e-3
