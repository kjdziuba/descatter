"""Unit tests E1e Part A requires before its controls may run.

Request 07, task 1, verbatim:
- n_m = 1 reproduces `forward` to 1e-12;
- k = 0 with n_inf = n_m gives Q_ext = 0 to 1e-9;
- halving a small Delta divides Q_sca by 4 +/- 5 %.
"""

from __future__ import annotations

import numpy as np
import pytest
import torch

from descatter import medium as md
from descatter import physics as ph


@pytest.fixture(scope="module")
def nu():
    return ph.wavenumber_grid()


@pytest.mark.parametrize("exact_mie", [False, True])
def test_n_m_one_reproduces_forward(nu, exact_mie):
    """A medium of index 1 is air, so nothing may change."""
    th = ph.Theta(f_beta=0.1, a_um=3.5, phi=0.2, n_inf=1.40)
    ref = ph.forward(nu, th, exact_mie=exact_mie)["A_app"].numpy()
    got = md.forward_medium(nu, th, n_m=1.0, exact_mie=exact_mie)["A_app"].numpy()
    worst = float(np.max(np.abs(got - ref)))
    assert worst <= 1e-12, f"n_m = 1 differs from forward by {worst:.3e} AU"


@pytest.mark.parametrize("n_m", [1.0, 1.44])
def test_index_matched_transparent_sphere_does_not_scatter(nu, n_m):
    """k = 0 and n_inf = n_m: the sphere is invisible, so Q_ext = 0.

    This is the control that the medium reduction is wired the right way
    round: if n/n_m were inverted, or nu were not scaled, the relative index
    would not be exactly 1 and Q_ext would not vanish.
    """
    k = torch.zeros_like(nu)
    n = torch.full_like(nu, n_m)
    q_mie = md.qext_mie_medium(nu, 3.5, n, k, n_m=n_m)
    q_ada = md.qext_ada_medium(nu, 3.5, n, k, n_m=n_m).numpy()
    assert float(np.max(np.abs(q_mie))) <= 1e-9, "exact Mie does not vanish"
    assert float(np.max(np.abs(q_ada))) <= 1e-9, "ADA does not vanish"


def test_halving_a_small_contrast_quarters_qsca(nu):
    """Rayleigh scaling: Q_sca goes as the squared contrast.

    With k = 0 and a small Delta = n_inf - n_m, Q_sca ~ (m^2 - 1)^2, so halving
    Delta must divide Q_sca by 4. Checked on the mean over the window, which is
    what "+/- 5 %" can sensibly apply to.
    """
    k = torch.zeros_like(nu)
    big, small = 2e-4, 1e-4
    _, q_big = md.q_mie_medium(nu, 3.5, torch.full_like(nu, md.WAX_N + big), k,
                               n_m=md.WAX_N)
    _, q_small = md.q_mie_medium(nu, 3.5, torch.full_like(nu, md.WAX_N + small), k,
                                 n_m=md.WAX_N)
    ratio = float(np.mean(q_big) / np.mean(q_small))
    assert abs(ratio - 4.0) / 4.0 <= 0.05, f"ratio {ratio:.4f}, expected 4 +/- 5 %"


def test_contrast_sign_is_what_drives_scattering(nu):
    """A sphere below the medium's index scatters as much as one above it.

    Not required by the request, but it is the reason E1e sweeps Delta < 0 as
    well, and it is cheap to pin down.
    """
    k = torch.zeros_like(nu)
    d = 5e-3
    _, q_up = md.q_mie_medium(nu, 3.5, torch.full_like(nu, md.WAX_N + d), k,
                              n_m=md.WAX_N)
    _, q_dn = md.q_mie_medium(nu, 3.5, torch.full_like(nu, md.WAX_N - d), k,
                              n_m=md.WAX_N)
    rel = float(np.max(np.abs(q_up - q_dn)) / np.max(q_up))
    assert rel <= 0.05, f"the two signs differ by {rel:.3%} of the peak"


def test_dn_zero_removes_the_dispersion_only(nu):
    """`dn_zero` must flatten the index without touching the chemistry."""
    th = ph.Theta(f_beta=0.1, a_um=3.5, phi=0.2, n_inf=md.WAX_N)
    out = md.forward_medium(nu, th, n_m=md.WAX_N, dn_zero=True)
    assert float(torch.max(torch.abs(out["n"] - md.WAX_N))) == 0.0
    assert float(torch.max(out["k"])) > 0.0, "k must survive dn_zero"
