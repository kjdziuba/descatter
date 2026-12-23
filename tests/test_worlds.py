import numpy as np
import pytest
import torch

from descatter import physics as ph
from descatter import worlds as wd


def _th(a, delta=0.06, fb=0.1):
    return torch.tensor([[fb, a, 0.2, 1.0, delta, 0, 0] + [0.0] * wd.N_FIXED],
                        dtype=torch.float64)


@pytest.mark.parametrize("a", [3.0, 4.0])
def test_s0_reproduces_part_e_data(a):
    from scripts.e1e_part_e import generate

    nu = ph.wavenumber_grid()
    keep = torch.isin(nu, wd.NU).numpy()
    ref = generate(nu, a, 0.06)[keep]
    got = wd.render(_th(a))[0].numpy()
    assert np.max(np.abs(got - ref)) < 1.0 * wd.SIGMA


@pytest.mark.parametrize("fam", list(wd.FAMILIES))
def test_level_zero_is_s0_and_level_one_is_not(fam):
    th = wd.sample_latents(2, 8, np.random.default_rng(0)).reshape(-1, len(wd.LATENTS))
    s0 = wd.render(th)
    assert torch.max((wd.render(th, wd.World(fam, 0.0)) - s0).abs()) < 1e-9
    tiny = torch.max((wd.render(th, wd.World(fam, 1e-4)) - s0).abs())
    full = torch.max((wd.render(th, wd.World(fam, 1.0)) - s0).abs())
    assert tiny < 0.05 * full and full > 3 * wd.SIGMA


def test_wax_index_is_an_exact_rescaling():
    """n_m -> s n_m equals a -> s a, with n and k divided by s (Part C, T1)."""
    from descatter import fastmie as fm

    x = torch.linspace(1, 9, 50, dtype=torch.float64)
    m = torch.full((50,), 1.05 - 0.03j, dtype=torch.complex128)
    s = 1.02
    assert torch.allclose(fm.q_app(x * s, m / s, None),
                          fm.q_app((x * s), (m * wd.N_M) / (s * wd.N_M), None))


def test_bags_differ_and_stay_in_range():
    th = wd.sample_latents(50, 64, np.random.default_rng(1))
    assert (th >= wd.LO).all() and (th <= wd.HI).all()
    assert th[..., 0].mean(1).std() > 0.1


def test_gaussian_dispersion_is_the_kramers_kronig_partner():
    nu = torch.arange(-4000, 7000, 1.0, dtype=torch.float64)
    dn, k = wd._nk(_th(3.0), nu, gauss=1.0, extra=0.02)
    num = ph.kk_dn(k, pad_factor=1.0)
    mid = (nu > 950) & (nu < 1800)
    assert torch.max((num - dn)[0, mid].abs()) < 0.01 * dn[0, mid].abs().max()


def test_groups_cover_every_family_once():
    assert sorted(sum(wd.GROUPS.values(), ())) == sorted(wd.FAMILIES)
