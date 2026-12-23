import torch

from descatter import meter as mt


def test_meter_size_and_order_invariance():
    m = mt.ErrorMeter().eval()
    assert 2.5e6 < mt.n_params(m) < 2.9e6
    x = torch.randn(2, 16, mt.N_FEAT)
    a, b = m(x)[0], m(x[:, torch.randperm(16)])[0]
    assert torch.allclose(a, b, atol=1e-5)


def test_unit_round_trip():
    z = torch.rand(5, mt.L)
    assert torch.allclose(mt.to_unit(mt.from_unit(z)), z, atol=1e-6)


def test_isotonic_recovers_a_monotone_map_and_ignores_noise_direction():
    s = torch.linspace(0, 1, 200)
    f = mt.isotonic(s, s**2)
    assert torch.max((f(s) - s**2).abs()) < 1e-3
    g = mt.isotonic(s, -s)                 # wrong direction: the best monotone fit is flat
    assert g(s).std() < 1e-6


def test_spearman():
    a = torch.arange(50.0)
    assert mt.spearman(a, a**3) > 0.999 and mt.spearman(a, -a) < -0.999
