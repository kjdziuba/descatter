"""E1e Part E task 0: tests 1-7 at every Part E geometry.

Request 14 task 2: "Unit tests 1-7 at every Part E geometry, with the
tolerances in request 12's amendment 2. A failing test stops the run."
G1 = (NA 0.50, eps 0.50) is outside every geometry Part D tested, so these
are not covered by tests/test_e1e_aperture.py.
"""

from __future__ import annotations

import numpy as np
import pytest

from descatter import aperture as ap
from descatter import medium as md
from descatter import physics as ph
from scripts.e1e_part_c import qext_na_medium
from scripts.e1e_part_e import GEOMETRIES, N_M, _precompute, _truth_nk

ANNULAR = {k: v for k, v in GEOMETRIES.items() if v[1] is not None}
RADII = [3.0, 3.5, 4.0]


def _rel(a, b):
    a, b = np.asarray(a), np.asarray(b)
    return float(np.max(np.abs(a - b) / np.abs(b)))


@pytest.fixture(scope="module")
def nk():
    nu = ph.wavenumber_grid()
    n, k = _truth_nk(nu, 0.06)
    return nu.numpy(), n, k


@pytest.mark.parametrize("name", list(ANNULAR))
def test_1_kernel_one_at_zero(name):
    ti, to = ap.annulus_angles(*ANNULAR[name], N_M)
    assert abs(ap.kernel_analytic([0.0], ti, to)[0] - 1.0) <= 1e-9


@pytest.mark.parametrize("name", list(ANNULAR))
def test_2_normalisation(name):
    """Cannot catch a wrong ILLUMINATION weighting; only test 5 does."""
    ti, to = ap.annulus_angles(*ANNULAR[name], N_M)
    mu = np.linspace(-1.0, 1.0, 60001)
    K = ap.kernel_analytic(np.arccos(np.clip(mu, -1.0, 1.0)), ti, to)
    assert abs(np.trapezoid(K, mu) - (np.cos(ti) - np.cos(to))) <= 1e-6


def test_3_cone_limit_matches_part_c(nk):
    nu, n, k = nk
    sel = slice(None, None, 37)
    pre = _precompute("cone", n_mu=801)
    pre2 = ap.AperturePrecompute(0.0, pre.th_out, n_mu=801,
                                 mu_lo=float(np.cos(pre.th_out)),
                                 kernel=lambda psi: ap.kernel_cone(psi, pre.th_out))
    x = 2.0 * np.pi * 3.5 * ph.UM_TO_CM * (N_M * nu[sel])
    m = n[sel] / N_M - 1j * k[sel] / N_M
    ref = (md.qext_mie_medium(nu[sel], 3.5, n[sel], k[sel], N_M)
           - qext_na_medium(nu[sel], 3.5, n[sel], k[sel], 0.50, n_m=N_M))
    assert _rel(ap.q_coll_fast(m, x, pre2), ref) <= 1e-5


def test_3_broken_air_cone_fails(nk):
    nu, n, k = nk
    sel = slice(None, None, 37)
    to_air = float(np.arcsin(0.50))
    pre = ap.AperturePrecompute(0.0, to_air, n_mu=801, mu_lo=float(np.cos(to_air)),
                                kernel=lambda psi: ap.kernel_cone(psi, to_air))
    x = 2.0 * np.pi * 3.5 * ph.UM_TO_CM * (N_M * nu[sel])
    m = n[sel] / N_M - 1j * k[sel] / N_M
    ref = (md.qext_mie_medium(nu[sel], 3.5, n[sel], k[sel], N_M)
           - qext_na_medium(nu[sel], 3.5, n[sel], k[sel], 0.50, n_m=N_M))
    assert _rel(ap.q_coll_fast(m, x, pre), ref) > 1e-5


def test_4_full_sphere(nk):
    nu, n, k = nk
    sel = slice(None, None, 53)
    K = ap.kernel_analytic(np.linspace(0.0, np.pi, 201), 0.0, np.pi)
    assert float(np.max(np.abs(K - 1.0))) <= 1e-6
    pre = ap.AperturePrecompute(0.0, np.pi, n_mu=20001)
    x = 2.0 * np.pi * 3.5 * ph.UM_TO_CM * (N_M * nu[sel])
    m = n[sel] / N_M - 1j * k[sel] / N_M
    _, qsca = md.q_mie_medium(nu[sel], 3.5, n[sel], k[sel], N_M)
    assert _rel(ap.q_coll_fast(m, x, pre), qsca) <= 1e-6


def _mc(psi, ti, to, n, rng, cos_weight=False):
    u = rng.uniform(np.cos(to), np.cos(ti), n)
    if cos_weight:
        u = u[rng.uniform(0, 1, n) < u / np.cos(ti)]
    th = np.arccos(u)
    phi = rng.uniform(0, 2 * np.pi, th.size)
    cs = np.cos(th) * np.cos(psi) + np.sin(th) * np.sin(psi) * np.cos(phi)
    hit = (cs <= np.cos(ti)) & (cs >= np.cos(to))
    return hit.mean(), hit.std(ddof=1) / np.sqrt(hit.size)


@pytest.mark.parametrize("psi_deg", [4.0, 10.0, 18.0, 26.0, 36.0])
def test_5_monte_carlo_at_G1(psi_deg):
    ti, to = ap.annulus_angles(*GEOMETRIES["G1"], N_M)
    psi = np.radians(psi_deg)
    mc, se = _mc(psi, ti, to, 1_000_000, np.random.default_rng(int(psi_deg)))
    q = ap.kernel_analytic([psi], ti, to)[0]
    assert abs(mc - q) <= 4 * se + 1e-12, f"MC {mc:.5f}+-{se:.5f} vs {q:.5f}"


def test_5_broken_cos_weighted_fails():
    ti, to = ap.annulus_angles(*GEOMETRIES["G1"], N_M)
    worst = 0.0
    for d in (4.0, 10.0, 18.0, 26.0, 36.0):
        psi = np.radians(d)
        mc, se = _mc(psi, ti, to, 1_000_000, np.random.default_rng(1000 + int(d)),
                     cos_weight=True)
        q = ap.kernel_analytic([psi], ti, to)[0]
        worst = max(worst, abs(mc - q) / max(se, 1e-15))
    assert worst > 4.0, (f"cos-weighted illumination differs by only {worst:.1f} "
                         "SE; the test cannot tell the weightings apart")


@pytest.mark.parametrize("name", list(ANNULAR))
@pytest.mark.parametrize("a_true", RADII)
def test_6_fast_matches_reference(name, a_true):
    import miepython

    nu = ph.wavenumber_grid().numpy()
    n, k = _truth_nk(ph.wavenumber_grid(), 0.06)
    sel = slice(None, None, 47)
    pre = _precompute(name)
    x = 2.0 * np.pi * a_true * ph.UM_TO_CM * (N_M * nu[sel])
    m = n[sel] / N_M - 1j * k[sel] / N_M
    fast = ap.q_coll_fast(m, x, pre)
    ref = np.array([2 * np.pi * np.trapezoid(
        np.ravel(miepython.i_unpolarized(m[i], float(x[i]), pre.mu, norm="qsca"))
        * pre.K, pre.mu) for i in range(x.size)])
    assert _rel(fast, ref) <= 1e-9


@pytest.mark.parametrize("name", list(ANNULAR))
def test_7_two_kernels_agree(name):
    ti, to = ap.annulus_angles(*ANNULAR[name], N_M)
    psi = np.linspace(0.001, 2 * to, 25)
    ka = ap.kernel_analytic(psi, ti, to, n_theta=4001)
    k2 = ap.kernel_2d(psi, ti, to, n_theta=2001, n_phi=3841)
    assert float(np.max(np.abs(k2 - ka))) <= 1e-4


def test_7_broken_cos_weighted_kernel_differs():
    ti, to = ap.annulus_angles(*GEOMETRIES["G1"], N_M)
    psi = np.linspace(0.001, 2 * to, 25)
    ka = ap.kernel_analytic(psi, ti, to, n_theta=4001)
    t = np.linspace(ti, to, 4001)
    w = np.sin(t) * np.cos(t)
    w = w / np.trapezoid(w, t)
    A = np.cos(t)[:, None] * np.cos(psi)[None, :]
    B = np.sin(t)[:, None] * np.sin(psi)[None, :]

    def frac_ge(c):
        out = np.where(c <= A - B, 1.0, 0.0)
        mid = (c > A - B) & (c < A + B)
        r = np.clip(np.where(B > 0, (c - A) / np.where(B > 0, B, 1.0), 0.0), -1, 1)
        return np.where(mid, np.arccos(r) / np.pi, out)

    kb = np.trapezoid((frac_ge(np.cos(to)) - frac_ge(np.cos(ti))) * w[:, None], t,
                      axis=0)
    assert float(np.max(np.abs(kb - ka))) >= 1e-3
