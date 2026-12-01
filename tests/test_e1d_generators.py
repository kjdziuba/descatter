"""Unit tests E1d requires before its controls may run.

docs/EXPERIMENTS.md, E1d: each generator must reproduce the homogeneous
exact-Mie result in its null limit, and the quadrature must have converged.
"""

from __future__ import annotations

import numpy as np
import pytest

from descatter import misspec as ms
from descatter import physics as ph


@pytest.fixture(scope="module")
def setup():
    nu = ph.wavenumber_grid()
    k = ph.tissue_k(nu, 0.1, 1.0)
    n = ph.N_INF_E1 if hasattr(ph, "N_INF_E1") else 1.40
    n_arr = (n + ph.kk_dn_extended(nu, lambda w: ph.tissue_k(w, 0.1, 1.0))).numpy()
    return nu.numpy(), n_arr, k.numpy()


def _rel(a, b):
    return float(np.max(np.abs(np.asarray(a) - np.asarray(b)) / np.abs(np.asarray(b))))


# --------------------------------------------------------------------------
# C: core-shell limits
# --------------------------------------------------------------------------
def test_core_shell_matches_homogeneous_when_dn_is_zero(setup):
    """With no index step the coated sphere IS a homogeneous sphere."""
    nu, n, k = setup
    ref = ph.qext_mie(nu, 3.5, n, k)
    got = ms.qext_core_shell(nu, 3.5, n, k, q=0.6, dn=0.0)
    assert _rel(got, ref) <= 1e-8, f"dn=0 relative error {_rel(got, ref):.2e}"


def test_core_shell_matches_shell_when_core_vanishes(setup):
    """q -> 0: all shell material."""
    nu, n, k = setup
    ref = ph.qext_mie(nu, 3.5, n, k)
    got = ms.qext_core_shell(nu, 3.5, n, k, q=1e-7, dn=0.05)
    assert _rel(got, ref) <= 1e-8, f"q->0 relative error {_rel(got, ref):.2e}"


def test_core_shell_matches_core_when_core_fills_it(setup):
    """q -> 1: all core material, so a homogeneous sphere of index n + dn."""
    nu, n, k = setup
    dn = 0.05
    ref = ph.qext_mie(nu, 3.5, n + dn, k)
    got = ms.qext_core_shell(nu, 3.5, n, k, q=1.0 - 1e-9, dn=dn)
    assert _rel(got, ref) <= 1e-8, f"q->1 relative error {_rel(got, ref):.2e}"


# --------------------------------------------------------------------------
# N: numerical aperture limits
# --------------------------------------------------------------------------
def test_na_zero_gives_plain_extinction(setup):
    nu, n, k = setup
    ref = ph.qext_mie(nu, 3.5, n, k)
    got = ms.qext_na(nu, 3.5, n, k, na=0.0)
    assert _rel(got, ref) <= 1e-12


def test_full_sphere_collection_gives_qsca(setup):
    """Collecting over the whole sphere must return miepython's Q_sca.

    NA = 1 is a half-angle of 90 degrees, i.e. the forward hemisphere, so this
    integrates explicitly to mu = -1 instead.
    """
    import miepython

    nu, n, k = setup
    sel = slice(None, None, 37)          # a sample of wavenumbers; this is slow
    nus, ns, ks = nu[sel], n[sel], k[sel]
    x = 2.0 * np.pi * 3.5 * 1e-4 * nus
    mu = np.linspace(-1.0, 1.0, 20001)
    got, ref = [], []
    for i in range(x.size):
        inten = np.ravel(miepython.i_unpolarized(ns[i] - 1j * ks[i], float(x[i]),
                                                 mu, norm="qsca"))
        got.append(2.0 * np.pi * np.trapezoid(inten, mu))
        ref.append(miepython.efficiencies_mx(np.array([ns[i] - 1j * ks[i]]),
                                             np.array([x[i]]))[1][0])
    assert _rel(got, ref) <= 1e-6, f"full-sphere vs Qsca rel error {_rel(got, ref):.2e}"


def test_na_removes_some_but_not_all_scatter(setup):
    """Sanity: a real NA collects part of the forward lobe, so 0 < collected < Qsca."""
    nu, n, k = setup
    coll = ms.qsca_collected(nu, 3.5, n, k, na=0.62)
    _, qsca = ms._mie_q(nu, 3.5, n, k)
    assert (coll > 0).all() and (coll < qsca).all()
    assert float(np.median(coll / qsca)) > 0.05


# --------------------------------------------------------------------------
# P: quadrature convergence
# --------------------------------------------------------------------------
def test_polydisperse_quadrature_has_converged(setup):
    """Doubling the nodes must move the effective Q by <= 1e-6 relative."""
    nu, n, k = setup
    a = ms.qext_polydisperse(nu, 3.5, n, k, s=0.10, n_nodes=21)
    b = ms.qext_polydisperse(nu, 3.5, n, k, s=0.10, n_nodes=42)
    assert _rel(a, b) <= 1e-6, f"quadrature not converged: {_rel(a, b):.2e}"


def test_polydisperse_null_limit(setup):
    nu, n, k = setup
    ref = ph.qext_mie(nu, 3.5, n, k)
    got = ms.qext_polydisperse(nu, 3.5, n, k, s=0.0)
    assert _rel(got, ref) <= 1e-12


# --------------------------------------------------------------------------
# The constraint the mac set: generators make data, never fits
# --------------------------------------------------------------------------
def test_generator_call_guard_detects_a_call(setup):
    nu, n, k = setup
    before = dict(ms.GENERATOR_CALLS)
    ms.assert_generators_not_in_fit(before, dict(ms.GENERATOR_CALLS))   # no call
    ms.qext_polydisperse(nu, 3.5, n, k, s=0.05, n_nodes=5)
    with pytest.raises(AssertionError, match="called during a fit"):
        ms.assert_generators_not_in_fit(before, dict(ms.GENERATOR_CALLS))
