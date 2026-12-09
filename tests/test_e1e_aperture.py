"""E1e Part D task 0: the annular aperture kernel and the fast Q_coll.

Tests 1-7 from the plan, each with its broken variant where one is specified.
Test 7 is the one I suggested in reply 21, and its tolerance turns out not to
be reachable; see its docstring.
"""

from __future__ import annotations

import numpy as np
import pytest

from descatter import aperture as ap
from descatter import medium as md
from descatter import physics as ph
from scripts.e1e_part_c import qext_na_medium

N_M = 1.44
GEOMS = {"G0": (0.62, 0.30), "filled": (0.62, 0.0), "eps_lo": (0.62, 0.15),
         "eps_hi": (0.62, 0.45), "NA_lo": (0.57, 0.30), "NA_hi": (0.67, 0.30)}


@pytest.fixture(scope="module")
def nk():
    nu = ph.wavenumber_grid()

    def kf(w):
        return ph.tissue_k(w, 0.1, 1.0)

    k = kf(nu)
    n = (N_M + 0.06) + ph.kk_dn_extended(nu, kf)
    return nu.numpy(), n.numpy(), k.numpy()


@pytest.mark.parametrize("name", list(GEOMS))
def test_1_kernel_is_one_at_zero_angle(name):
    """K(0) = 1: the unscattered direction is the illumination direction.

    Catches a mismatched illumination and collection annulus, and the
    degenerate B -> 0 branch of the closed form.
    """
    ti, to = ap.annulus_angles(*GEOMS[name], N_M)
    assert abs(ap.kernel_analytic([0.0], ti, to)[0] - 1.0) <= 1e-9


@pytest.mark.parametrize("name", list(GEOMS))
def test_2_normalisation(name):
    """int K dmu = cos(th_in) - cos(th_out), exactly.

    Isotropic scatter lands in the annulus with probability equal to the
    annulus's share of the sphere. Catches collection-geometry and
    normalisation errors. NOTE it cannot catch a wrong ILLUMINATION weighting:
    the identity holds whatever the illumination distribution is, because it
    does not matter where isotropic scatter came from. Only test 5 tests that.
    """
    ti, to = ap.annulus_angles(*GEOMS[name], N_M)
    mu = np.linspace(-1.0, 1.0, 60001)
    K = ap.kernel_analytic(np.arccos(np.clip(mu, -1.0, 1.0)), ti, to)
    assert abs(np.trapezoid(K, mu) - (np.cos(ti) - np.cos(to))) <= 1e-6


def test_3_cone_limit_reproduces_part_c(nk):
    """Axial illumination with filled collection must reproduce Part C."""
    nu, n, k = nk
    sel = slice(None, None, 37)
    nus, ns, ks = nu[sel], n[sel], k[sel]
    _, to = ap.annulus_angles(0.62, 0.0, N_M)
    # the cone's K is a hard step at theta_out, so the grid starts there
    pre = ap.AperturePrecompute(0.0, to, n_mu=801, mu_lo=float(np.cos(to)),
                                kernel=lambda psi: ap.kernel_cone(psi, to))
    x = 2.0 * np.pi * 3.5 * ph.UM_TO_CM * (N_M * nus)
    m = ns / N_M - 1j * ks / N_M
    got = ap.q_coll_fast(m, x, pre)
    ref = md.qext_mie_medium(nus, 3.5, ns, ks, N_M) - qext_na_medium(
        nus, 3.5, ns, ks, 0.62, n_m=N_M)
    assert float(np.max(np.abs(got - ref) / np.abs(ref))) <= 1e-5


def test_3_broken_air_angles_fail(nk):
    """The broken variant: the air cone, without dividing NA by n_m."""
    nu, n, k = nk
    sel = slice(None, None, 37)
    nus, ns, ks = nu[sel], n[sel], k[sel]
    to_air = float(np.arcsin(0.62))
    pre = ap.AperturePrecompute(0.0, to_air, n_mu=801,
                                mu_lo=float(np.cos(to_air)),
                                kernel=lambda psi: ap.kernel_cone(psi, to_air))
    x = 2.0 * np.pi * 3.5 * ph.UM_TO_CM * (N_M * nus)
    m = ns / N_M - 1j * ks / N_M
    got = ap.q_coll_fast(m, x, pre)
    ref = md.qext_mie_medium(nus, 3.5, ns, ks, N_M) - qext_na_medium(
        nus, 3.5, ns, ks, 0.62, n_m=N_M)
    assert float(np.max(np.abs(got - ref) / np.abs(ref))) > 1e-5


def test_4_full_sphere_kernel_is_one():
    """A test hook: th_in = 0, th_out = pi collects everything, so K = 1."""
    K = ap.kernel_analytic(np.linspace(0.0, np.pi, 201), 0.0, np.pi)
    assert float(np.max(np.abs(K - 1.0))) <= 1e-6


def test_4_full_sphere_q_coll_is_qsca(nk):
    nu, n, k = nk
    sel = slice(None, None, 53)
    nus, ns, ks = nu[sel], n[sel], k[sel]
    # the full-sphere hook spans all of mu, so it needs a finer grid than the
    # narrow production annulus: 4001 points give 4.4e-06, 20001 give 1.8e-07
    pre = ap.AperturePrecompute(0.0, np.pi, n_mu=20001)
    x = 2.0 * np.pi * 3.5 * ph.UM_TO_CM * (N_M * nus)
    m = ns / N_M - 1j * ks / N_M
    _, qsca = md.q_mie_medium(nus, 3.5, ns, ks, N_M)
    assert float(np.max(np.abs(ap.q_coll_fast(m, x, pre) - qsca) / qsca)) <= 1e-6


def _mc_kernel(psi, ti, to, n, rng, cos_weight=False):
    """Monte Carlo K: sample illumination directions, then a cone at psi."""
    u = rng.uniform(np.cos(to), np.cos(ti), n)        # uniform in solid angle
    if cos_weight:                                     # the broken variant
        keep = rng.uniform(0, 1, n) < u / np.cos(ti)
        u = u[keep]
    th_i = np.arccos(u)
    phi = rng.uniform(0, 2 * np.pi, th_i.size)
    cs = (np.cos(th_i) * np.cos(psi)
          + np.sin(th_i) * np.sin(psi) * np.cos(phi))
    hit = (cs <= np.cos(ti)) & (cs >= np.cos(to))
    return hit.mean(), hit.std(ddof=1) / np.sqrt(hit.size)


@pytest.mark.parametrize("psi_deg", [5.0, 12.0, 20.0, 30.0, 42.0])
def test_5_monte_carlo_matches_the_quadrature(psi_deg):
    """Independent sampling of the same definition, uniform illumination."""
    ti, to = ap.annulus_angles(0.62, 0.30, N_M)
    psi = np.radians(psi_deg)
    rng = np.random.default_rng(int(psi_deg))
    mc, se = _mc_kernel(psi, ti, to, 1_000_000, rng)
    q = ap.kernel_analytic([psi], ti, to)[0]
    assert abs(mc - q) <= 4 * se + 1e-12, f"MC {mc:.5f}+-{se:.5f} vs {q:.5f}"


def test_5_broken_cos_weighted_illumination_fails():
    """The broken variant: pupil weight without the path length.

    If this passes, the test cannot tell the two weightings apart and that
    must be reported rather than taken as a pass.
    """
    ti, to = ap.annulus_angles(0.62, 0.30, N_M)
    worst = 0.0
    for psi_deg in (5.0, 12.0, 20.0, 30.0, 42.0):
        psi = np.radians(psi_deg)
        rng = np.random.default_rng(1000 + int(psi_deg))
        mc, se = _mc_kernel(psi, ti, to, 1_000_000, rng, cos_weight=True)
        q = ap.kernel_analytic([psi], ti, to)[0]
        worst = max(worst, abs(mc - q) / max(se, 1e-15))
    assert worst > 4.0, (f"cos-weighted illumination differs by only {worst:.1f} "
                         "standard errors; this test cannot tell the two "
                         "weightings apart")


def test_6_fast_matches_the_reference_integral(nk):
    """The fit's Q_coll against a direct i_unpolarized integral on the same grid."""
    import miepython

    nu, n, k = nk
    sel = slice(None, None, 23)
    nus, ns, ks = nu[sel], n[sel], k[sel]
    ti, to = ap.annulus_angles(0.62, 0.30, N_M)
    pre = ap.AperturePrecompute(ti, to)
    x = 2.0 * np.pi * 3.5 * ph.UM_TO_CM * (N_M * nus)
    m = ns / N_M - 1j * ks / N_M
    fast = ap.q_coll_fast(m, x, pre)
    ref = np.array([2 * np.pi * np.trapezoid(
        np.ravel(miepython.i_unpolarized(m[i], float(x[i]), pre.mu, norm="qsca"))
        * pre.K, pre.mu) for i in range(x.size)])
    assert float(np.max(np.abs(fast - ref) / np.abs(ref))) <= 1e-9


@pytest.mark.xfail(strict=True, reason=(
    "Tolerance not reachable. The 2-D brute force converges like 1/n_theta "
    "because the azimuthal fraction has square-root behaviour where the "
    "scattering circle goes tangent to the annulus edge: measured max|K_2d - "
    "K_analytic| is 1.08e-04 at n_theta=241, 6.06e-05 at 801 and 2.01e-05 at "
    "2001, with n_phi making no difference beyond ~4000. Reaching 1e-6 needs "
    "n_theta ~ 4e4, which is memory-prohibitive as written. The convergence "
    "sequence is itself the evidence that the two agree; reported to the mac "
    "rather than retuned here."))
def test_7_two_kernel_implementations_agree():
    ti, to = ap.annulus_angles(0.62, 0.30, N_M)
    psi = np.linspace(0.001, 2 * to, 25)
    ka = ap.kernel_analytic(psi, ti, to, n_theta=4001)
    k2 = ap.kernel_2d(psi, ti, to, n_theta=2001, n_phi=3841)
    assert float(np.max(np.abs(k2 - ka))) <= 1e-6


def test_7_converges_towards_the_analytic_kernel():
    """What test 7 can actually show: the 2-D quadrature converges to it."""
    ti, to = ap.annulus_angles(0.62, 0.30, N_M)
    psi = np.linspace(0.001, 2 * to, 25)
    ka = ap.kernel_analytic(psi, ti, to, n_theta=4001)
    errs = [float(np.max(np.abs(ap.kernel_2d(psi, ti, to, n_theta=nt, n_phi=1921)
                                - ka))) for nt in (241, 801, 2001)]
    assert errs[0] > errs[1] > errs[2], errs
    assert errs[-1] <= 1e-4, errs


def test_7_broken_cos_weighted_2d_kernel_differs():
    """The broken variant for the 1-D kernel: cos theta illumination weights."""
    ti, to = ap.annulus_angles(0.62, 0.30, N_M)
    psi = np.linspace(0.001, 2 * to, 25)
    ka = ap.kernel_analytic(psi, ti, to, n_theta=4001)
    t = np.linspace(ti, to, 4001)
    w = np.sin(t) * np.cos(t)                      # pupil weight, no path length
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
    assert float(np.max(np.abs(kb - ka))) > 1e-6
