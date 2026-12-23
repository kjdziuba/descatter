import numpy as np
import pytest
import torch

from descatter import aperture as ap
from descatter import fastmie as fm


def _points(seed=0, n=400):
    r = np.random.default_rng(seed)
    x = r.uniform(0.8, 12.0, n)
    m = r.uniform(0.92, 1.35, n) - 1j * r.uniform(0.0, 0.12, n)
    return x, m


def test_solid_sphere_matches_miepython():
    import miepython

    x, m = _points()
    a, b = fm.mie_ab(torch.tensor(x), torch.tensor(m))
    ref = miepython.efficiencies_mx(m, x)[0]
    assert np.max(np.abs(fm.q_ext(torch.tensor(x), a, b).numpy() / ref - 1)) < 1e-6


@pytest.mark.parametrize("na,eps", [(0.5, 0.5), (0.62, 0.3), (0.45, 0.6)])
def test_collected_light_matches_aperture_module(na, eps):
    x, m = _points(1, 120)
    pre = ap.AperturePrecompute(*ap.annulus_angles(na, eps, 1.44))
    a, b = fm.mie_ab(torch.tensor(x), torch.tensor(m))
    got = fm.q_coll(torch.tensor(x), a, b, fm.CollectionKernel(pre)).numpy()
    ref = ap.q_coll_fast(m, x, pre)
    assert np.max(np.abs(got - ref)) < 1e-6 * np.max(np.abs(ref))


def test_coated_sphere_matches_scattnlay():
    scattnlay = pytest.importorskip("scattnlay")
    x, m = _points(2)
    r = np.random.default_rng(3)
    q, dn = r.uniform(0.3, 0.9, x.size), r.uniform(-0.05, 0.08, x.size)
    a, b = fm.mie_ab(torch.tensor(x), torch.tensor(m), torch.tensor(m + dn), torch.tensor(q))
    got = fm.q_ext(torch.tensor(x), a, b).numpy()
    res = scattnlay.scattnlay(np.column_stack([q * x, x]),
                              np.column_stack([np.conj(m + dn), np.conj(m)]))
    assert np.max(np.abs(got / np.ravel(res[1]) - 1)) < 1e-6


def test_coated_reduces_to_solid():
    x, m = map(torch.tensor, _points(4))
    a0, b0 = fm.mie_ab(x, m)
    a1, b1 = fm.mie_ab(x, m, m, 0.6)
    assert torch.max((a0 - a1).abs()) < 1e-9 and torch.max((b0 - b1).abs()) < 1e-9


def test_mixed_batch_equals_single_points():
    x, m = map(torch.tensor, _points(5, 30))
    a, b = fm.mie_ab(x, m)
    batch = fm.q_ext(x, a, b)
    single = torch.stack([fm.q_ext(x[i:i+1], *fm.mie_ab(x[i:i+1], m[i:i+1]))[0]
                          for i in range(30)])
    assert torch.max((batch - single).abs()) < 1e-9
