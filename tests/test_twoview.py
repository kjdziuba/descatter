import numpy as np
import torch

from descatter import physics as ph
from descatter import twoview as tv
from scripts import e4_information as e4

NU = ph.wavenumber_grid()
PHYS = tv.TwoViewPhysics(NU)


def _batch(n=6, **kw):
    return tv.simulate(PHYS, n, torch.Generator().manual_seed(0), **kw)


def test_physics_agrees_with_the_design_check():
    p = e4.truth(3.5, 0.06, ("ftir", "qcl"), "bands")
    s = torch.zeros(1, tv.N_STATE, dtype=ph.DTYPE)
    s[0, 0], s[0, 1], s[0, 2] = np.log(3.5), 0.06, np.log(0.2)
    y = PHYS(s, torch.tensor([[p[3], p[4]]]))[0].numpy()[:, e4.KEEP].ravel()
    np.testing.assert_allclose(y, e4.spectra(p[None], ("ftir", "qcl"), "bands")[0], atol=1e-7)


def test_size_and_wax_blindness():
    net = tv.TwoViewNet(NU)
    assert 4.0e6 < sum(p.numel() for p in net.parameters()) < 4.4e6
    torch.nn.init.normal_(net.head.weight)
    b = _batch(80)
    net.fit_components(b["y"])
    y2 = b["y"].clone()
    y2[..., (NU >= 1340) & (NU <= 1490)] += 5.0
    with torch.no_grad():
        assert torch.equal(net(b["y"], b["optics"])[0], net(y2, b["optics"])[0])


def test_truth_rebuilds_to_the_noise_and_a_wrong_radius_does_not():
    b = _batch(32)
    wax = (NU >= 1340) & (NU <= 1490)
    mean = (b["state"] - tv.PRIOR_MEAN) / tv.PRIOR_SD
    right, ok = tv.rebuild_loss(PHYS, mean, b["optics"], b["y"], b["sigma"], wax, scale=1.0)
    assert ok == 1 and abs(right - 0.534) < 0.03      # E log(1 + z^2), z standard normal
    mean = mean.clone()
    mean[:, 0] += 0.5
    assert tv.rebuild_loss(PHYS, mean, b["optics"], b["y"], b["sigma"], wax, scale=1.0)[0] > 2 * right


def test_gradients_reach_network_and_optics():
    net = tv.TwoViewNet(NU, tv.Config(64, 1, 4, 64))
    b = _batch(80)
    net.fit_components(b["y"])
    b = {k: v[:16] for k, v in b.items()}
    o = torch.tensor([0.5, 0.3], dtype=ph.DTYPE, requires_grad=True)
    mean, _ = net(b["y"], o.expand(16, 2))
    loss, _ = tv.rebuild_loss(PHYS, mean, o.expand(16, 2), b["y"], b["sigma"],
                              (NU >= 1340) & (NU <= 1490))
    loss.backward()
    assert o.grad.isfinite().all() and (o.grad != 0).all()
    assert net.head.bias.grad.isfinite().all() and net.head.bias.grad.abs().sum() > 0


def test_same_optics_control_really_is_one_instrument():
    b = _batch(8, arm="twice")
    d = (b["y"][:, 0] - b["y"][:, 1]) / b["sigma"][:, :1]
    assert abs(d.std() - 2**0.5) < 0.05


def test_arms_share_their_draws_and_differ_only_in_the_second_spectrum():
    two, twice, shuf = (_batch(12, arm=a) for a in tv.ARMS)
    for other in (twice, shuf):
        assert torch.equal(two["state"], other["state"])
        assert torch.allclose(two["y"][:, 0], other["y"][:, 0])
    assert torch.equal(shuf["optics"][:, 1], two["optics"][:, 1].roll(1, 0))
    assert ((shuf["y"][:, 1] - two["y"][:, 1]).abs().amax(-1) > 10 * two["sigma"][:, 1]).all()


def test_stresses_touch_what_they_should():
    clean = _batch(12)
    # vanishing stress is no stress
    s, o = clean["state"], clean["optics"]
    assert torch.allclose(PHYS(s, o, 1e-6), PHYS(s, o), atol=1e-9)
    assert (PHYS(s, o, 0.1) - PHYS(s, o)).abs().max() > clean["sigma"].min()
    for st in (tv.Stress(fringe=0.03), tv.Stress(neighbour=0.95)):
        b = _batch(12, stress=st)
        pred = PHYS(b["state"], b["optics"])
        off = ((b["y"] - pred) / b["sigma"][..., None]).pow(2).mean(-1)
        assert (off[:, 0] < 1.5).all() and off[:, 1].median() > 5


def test_trimming_the_mie_series_changes_nothing(monkeypatch):
    b = _batch(12)
    fast = PHYS(b["state"], b["optics"])
    monkeypatch.setattr(tv.mt, "n_terms", lambda x: tv.N_MAX)
    assert torch.allclose(fast, PHYS(b["state"], b["optics"]), rtol=0, atol=1e-11)


def test_top_up_after_rejections(monkeypatch):
    """Every third state is thrown away; the pool must still fill, once each."""
    real, sizes = tv.TwoViewPhysics.forward, []

    def lossy(self, s, o, spread=0.0):
        y = real(self, s, o, spread)
        sizes.append(len(y))
        y[::3] = torch.nan
        return y
    monkeypatch.setattr(tv.TwoViewPhysics, "forward", lossy)
    b = _batch(90, arm="shuffled")
    assert len(b["y"]) == 90 and b["y"].isfinite().all() and sizes == [90, 64]
