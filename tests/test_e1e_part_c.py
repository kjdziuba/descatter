"""E1e Part C: the in-medium generators, and the fixed refit (T1-T3).

The refit tests are the ones that matter. Part B's refit never moved, and
nothing caught it because every test there covered a pure helper function and
none exercised the refit. These start the refit from a lambda = 1 profile
solution, exactly as Part B's did, and require it to recover a KNOWN offset.
The broken variant is run too, so "this test would catch it" is demonstrated
rather than asserted.
"""

from __future__ import annotations

import json

import numpy as np
import pytest
import torch

from descatter import medium as md
from descatter import misspec as ms
from descatter import physics as ph
from descatter import refit as rf
from scripts._e1e_c_task0 import FIXTURE, PART_B_CASES, _pieces, _stored_lambda1
from scripts.e1e_part_c import (N_M, qext_na_medium, qext_polydisperse_medium)

RADII = [3.0, 3.5, 4.0]
B_TOL = 0.1


@pytest.fixture(scope="module")
def nk():
    nu = ph.wavenumber_grid()

    def kf(w):
        return ph.tissue_k(w, 0.1, 1.0)

    k = kf(nu)
    n = (N_M + 0.06) + ph.kk_dn_extended(nu, kf)
    return nu.numpy(), n.numpy(), k.numpy()


def _rel(a, b):
    a, b = np.asarray(a), np.asarray(b)
    return float(np.max(np.abs(a - b) / np.abs(b)))


# --------------------------------------------------------------------------
# generators, as Part C lists them
# --------------------------------------------------------------------------
def test_polydisperse_at_n_m_one_is_e1ds(nk):
    nu, n, k = nk
    got = qext_polydisperse_medium(nu, 3.5, n, k, 0.10, n_m=1.0)
    ref = ms.qext_polydisperse(nu, 3.5, n, k, 0.10)
    assert _rel(got, ref) <= 1e-10


def test_na_at_n_m_one_is_e1ds(nk):
    nu, n, k = nk
    got = qext_na_medium(nu, 3.5, n, k, 0.62, n_m=1.0)
    ref = ms.qext_na(nu, 3.5, n, k, 0.62)
    assert _rel(got, ref) <= 1e-10


def test_polydisperse_null_is_the_medium_mie(nk):
    nu, n, k = nk
    got = qext_polydisperse_medium(nu, 3.5, n, k, 0.0)
    ref = md.qext_mie_medium(nu, 3.5, n, k, N_M)
    assert _rel(got, ref) <= 1e-8


def test_na_null_is_the_medium_mie(nk):
    nu, n, k = nk
    got = qext_na_medium(nu, 3.5, n, k, 0.0)
    ref = md.qext_mie_medium(nu, 3.5, n, k, N_M)
    assert _rel(got, ref) <= 1e-8


def test_polydisperse_quadrature_has_converged(nk):
    nu, n, k = nk
    a = qext_polydisperse_medium(nu, 3.5, n, k, 0.10, n_nodes=21)
    b = qext_polydisperse_medium(nu, 3.5, n, k, 0.10, n_nodes=42)
    assert _rel(a, b) <= 1e-6


def test_explicit_full_sphere_integral_gives_in_medium_qsca(nk):
    """The same physics by E1d's own route: integrate over the whole sphere.

    This is what the plan's check is after -- that the collected-scatter
    integral in the medium reproduces Q_sca -- done the way E1d's
    `test_full_sphere_collection_gives_qsca` does it, over mu in [-1, 1].
    """
    import miepython

    nu, n, k = nk
    sel = slice(None, None, 53)
    nus, ns, ks = nu[sel], n[sel], k[sel]
    x = 2.0 * np.pi * 3.5 * ph.UM_TO_CM * (N_M * nus)
    m = ns / N_M - 1j * ks / N_M
    mu = np.linspace(-1.0, 1.0, 20001)
    full = np.array([2.0 * np.pi * np.trapezoid(
        np.ravel(miepython.i_unpolarized(m[i], float(x[i]), mu, norm="qsca")), mu)
        for i in range(x.size)])
    _, qsca = md.q_mie_medium(nus, 3.5, ns, ks, N_M)
    assert _rel(full, qsca) <= 1e-6




def _cone_integral(nus, ns, ks, a_um, mu_min, n_m):
    """2*pi * int_{mu_min}^{1} i_unpolarized dmu, in the medium.

    Deliberately written WITHOUT calling `qsca_collected`, so it is an
    independent check of the generator rather than the same code twice.
    """
    import miepython

    x = 2.0 * np.pi * a_um * ph.UM_TO_CM * (n_m * np.asarray(nus))
    m = np.asarray(ns) / n_m - 1j * np.asarray(ks) / n_m
    mu = np.linspace(mu_min, 1.0, 4001)
    return np.array([2.0 * np.pi * np.trapezoid(
        np.ravel(miepython.i_unpolarized(m[i], float(x[i]), mu, norm="qsca")), mu)
        for i in range(x.size)])


def test_the_paraffin_cone_uses_NA_over_n_m(nk):
    """The arm N generator must refract the cone: half-angle asin(NA/n_m).

    This is the only generator test that would notice a missing division by
    n_m. Every other one runs at n_m = 1 or NA = 0, where NA and NA/n_m are
    the same number or the cone is empty.
    """
    nu, n, k = nk
    sel = slice(None, None, 53)
    nus, ns, ks = nu[sel], n[sel], k[sel]
    collected = (md.qext_mie_medium(nus, 3.5, ns, ks, N_M)
                 - qext_na_medium(nus, 3.5, ns, ks, 0.62))
    mu_min = float(np.cos(np.arcsin(0.62 / N_M)))
    assert _rel(collected, _cone_integral(nus, ns, ks, 3.5, mu_min, N_M)) <= 1e-5


def test_the_air_cone_is_the_wrong_answer(nk):
    """The broken variant: forgetting to divide by n_m widens the cone.

    asin(0.62) = 38.3 degrees against asin(0.62/1.44) = 25.5, so the air cone
    collects more. If this passed, the test above could not tell the two apart.
    """
    nu, n, k = nk
    sel = slice(None, None, 53)
    nus, ns, ks = nu[sel], n[sel], k[sel]
    collected = (md.qext_mie_medium(nus, 3.5, ns, ks, N_M)
                 - qext_na_medium(nus, 3.5, ns, ks, 0.62))
    mu_air = float(np.cos(np.arcsin(0.62)))
    assert _rel(collected, _cone_integral(nus, ns, ks, 3.5, mu_air, N_M)) > 1e-5


# --------------------------------------------------------------------------
# the refit: T1, T2, T3, and the broken variant
# --------------------------------------------------------------------------
@pytest.mark.skipif(not PART_B_CASES.exists(), reason="needs Part B's cases")
@pytest.mark.parametrize("n_m_fit", [1.42, 1.46])
@pytest.mark.parametrize("a_true", RADII)
def test_T1_refit_finds_a_known_small_offset(a_true, n_m_fit):
    """The exact in-medium symmetry puts the optimum at n_m_true/n_m_fit."""
    predicted = 100.0 * (N_M / n_m_fit - 1.0)
    st = _stored_lambda1(lambda x: x["kind"] == "armM"
                         and x["n_m_fit"] == n_m_fit and x["a_um"] == a_true)
    p, resid = _pieces(a_true, a_true, n_m_fit)
    fn = p.free_names
    r = rf.refit_free_a(resid, [st[n] for n in fn], [p.bounds[n] for n in fn])
    b = 100.0 * (r.x[fn.index("a_um")] / a_true - 1.0)
    assert abs(b - predicted) <= B_TOL, f"b {b:+.4f} vs predicted {predicted:+.4f}"
    assert r.chi2 <= 1e-3, f"chi2 {r.chi2:.3e}"


@pytest.mark.skipif(not FIXTURE.exists(), reason="needs task 0's stored T2 starts")
@pytest.mark.parametrize("a_true", RADII)
def test_T2_refit_finds_a_known_large_offset(a_true):
    """+7 %, and 1.07 is deliberately not a grid point."""
    st = json.loads(FIXTURE.read_text())["starts"][str(a_true)]
    p, resid = _pieces(a_true, 1.07 * a_true, N_M)
    fn = p.free_names
    r = rf.refit_free_a(resid, [st[n] for n in fn], [p.bounds[n] for n in fn])
    b = 100.0 * (r.x[fn.index("a_um")] / a_true - 1.0)
    assert abs(b - 7.0) <= B_TOL, f"b {b:+.4f} vs predicted +7.0"
    assert r.chi2 <= 1e-3, f"chi2 {r.chi2:.3e}"


@pytest.mark.skipif(not PART_B_CASES.exists(), reason="needs Part B's cases")
@pytest.mark.parametrize("a_true", RADII)
def test_T3_refit_leaves_a_correct_fit_alone(a_true):
    """The fix must not push a correct fit off its answer."""
    st = _stored_lambda1(lambda x: x["kind"] == "case"
                         and abs(x["delta"] - 0.06) < 1e-9 and x["a_um"] == a_true)
    p, resid = _pieces(a_true, a_true, N_M)
    fn = p.free_names
    r = rf.refit_free_a(resid, [st[n] for n in fn], [p.bounds[n] for n in fn])
    b = 100.0 * (r.x[fn.index("a_um")] / a_true - 1.0)
    assert abs(b) <= B_TOL, f"b {b:+.6f}"
    assert r.chi2 <= 1e-6, f"chi2 {r.chi2:.3e}"


@pytest.mark.skipif(not PART_B_CASES.exists(), reason="needs Part B's cases")
@pytest.mark.parametrize("a_true", RADII)
def test_the_broken_variant_fails_T1(a_true):
    """Part B's own refit must NOT pass T1.

    Without this, "the new refit works" rests on the new numbers alone. The
    broken variant evaluates 128-168 times and still returns b = 0.000000 %,
    so it is not a question of effort: a scalar quasi-Newton cannot find the
    coordinated three-parameter move the symmetry requires.
    """
    from scipy.optimize import minimize

    st = _stored_lambda1(lambda x: x["kind"] == "armM"
                         and x["n_m_fit"] == 1.42 and x["a_um"] == a_true)
    p, resid = _pieces(a_true, a_true, 1.42)
    fn = p.free_names
    bd = [p.bounds[n] for n in fn]
    s0 = np.clip([st[n] for n in fn], [b[0] for b in bd], [b[1] for b in bd])
    r = minimize(lambda v: float(resid(v) @ resid(v)), s0, method="L-BFGS-B",
                 bounds=bd, options={"maxiter": 4000, "maxfun": 40000, "eps": 1e-7})
    b = 100.0 * (r.x[fn.index("a_um")] / a_true - 1.0)
    passes = abs(b - 1.408) <= B_TOL and r.fun <= 1e-3
    assert not passes, (f"Part B's refit passed T1 (b {b:+.4f}, chi2 {r.fun:.3e}); "
                        "the test must be wrong, since Part B's record shows it "
                        "does not move")
