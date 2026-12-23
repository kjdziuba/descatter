"""The interpolated geometry in e4 against `optics.observe`, off the knots."""

import numpy as np
import torch

from descatter import optics as op
from descatter import physics as ph
from scripts import e4_information as e4


def test_spectra_match_observe_off_the_knots():
    views = ("ftir", "qcl")
    p = e4.truth(3.5, 0.06, views, "e1")
    p[3], p[4] = 0.5273, 0.2381
    got = e4.spectra(p[None], views, "e1")[0].reshape(2, -1)

    def kf(w):
        return ph.tissue_k(w, 0.1, 1.0)
    n = p[1] + ph.kk_dn_extended(e4.NU, kf)
    insts = [op.FTIR.with_geometry(eps_col=p[3], eps_ill=p[3]), op.QCL.with_geometry(na_ill=p[4])]
    ref = op.observe(e4.NU, torch.tensor([3.5], dtype=ph.DTYPE), n[None], kf(e4.NU)[None],
                     torch.tensor([0.2], dtype=ph.DTYPE),
                     [(i, i.geometry.matrices()) for i in insts])[0]
    # well under the noise, which is about 1e-3
    np.testing.assert_allclose(got, ref.numpy()[:, e4.KEEP], atol=2e-6)


def test_delta_crit_reproduces_the_registered_values():
    assert abs(e4.delta_crit(434) - 50.3) < 0.1
    assert abs(e4.delta_crit(357) - 45.8) < 0.1


def test_a_batch_equals_its_rows():
    views = ("ftir", "qcl")
    p = e4.truth(3.0, 0.06, views, "bands")
    q = p + np.r_[0.4, 0.01, 0.02, 0.05, 0.1, np.full(18, 0.01)]
    both = e4.spectra(np.stack([p, q]), views, "bands")
    for row, one in zip(both, (p, q)):
        np.testing.assert_allclose(row, e4.spectra(one[None], views, "bands")[0], atol=1e-10)
