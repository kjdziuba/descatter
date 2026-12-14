"""Positive and negative controls on synthetic cubes with known scatter."""
import numpy as np
from fastapi.testclient import TestClient

from explorer import layers, synth
from explorer.preprocess import Settings, run
from explorer.server import create_app


def _corr(a, b):
    return float(np.corrcoef(a, b)[0, 1])


def _zones(c):
    t = synth.ground_truth(0)["scatter"].ravel()[c.tissue_idx]
    return t > 0.5, t < 0.01          # edge, interior


def test_dispersive_map_fires_at_edges_only():
    c = synth.make(0)
    edge, interior = _zones(c)
    r = run(c.tissue_spectra(), c.wn, Settings(), c.default_cut)
    d = r.coef["emsc_dispersive_rel"]
    assert abs(np.median(d[edge])) > 0.05            # positive control
    assert abs(np.median(d[interior])) < 0.01        # negative control


def test_amide1_shift_map_fires_at_edges_only():
    c = synth.make(0)
    edge, interior = _zones(c)
    r = run(c.tissue_spectra(), c.wn, Settings(), c.default_cut)
    shift = layers.peak_position(r.corrected, r.wn) - layers.peak_position(r.absorb, r.wn)
    assert np.median(shift[edge]) > 1.0
    assert abs(np.median(shift[interior])) < 0.2


def test_mie_basis_keeps_fit_well_conditioned():
    c = synth.make(0)
    r = run(c.tissue_spectra(), c.wn, Settings(emsc_mie=6), c.default_cut)
    assert 0.5 < np.median(r.coef["emsc_b"]) < 2.0


def test_identical_settings_give_zero_delta():
    app = create_app([])
    cl = TestClient(app)
    m = cl.post("/api/load", json={"id": "synth:g0", "settings": {"emsc_mie": 4}}).json()
    cl.post("/api/classify")
    cl.post("/api/snapshot")
    m = cl.post("/api/preprocess", json={}).json()
    names = {l["name"] for l in m["layers"]}
    assert "ab_class_flip" in names and "ab_latent_shift" in names
    flip = np.frombuffer(cl.get("/api/layer/ab_class_flip").content, np.float32)
    shift = np.frombuffer(cl.get("/api/layer/ab_latent_shift").content, np.float32)
    assert flip.sum() == 0 and np.abs(shift).max() < 1e-5


def test_settings_change_flips_some_pixels_and_logs():
    cl = TestClient(create_app([]))
    cl.post("/api/load", json={"id": "synth:g0", "settings": {"emsc_mie": 4}})
    meta = cl.post("/api/classify").json()
    assert "validate on group" in meta["classifier"]["split"]        # group split, not pixel split
    assert meta["classifier"]["val_macro_f1"] > 0.8
    cl.post("/api/snapshot")
    cl.post("/api/preprocess", json={"emsc": False})
    flip = np.frombuffer(cl.get("/api/layer/ab_class_flip").content, np.float32)
    assert flip.sum() > 0
    events = [e["event"] for e in cl.get("/api/log").json()]
    assert events.count("view_settings") >= 2 and "snapshot_A" in events


def test_selection_stats_and_spectrum():
    cl = TestClient(create_app([]))
    m = cl.post("/api/load", json={"id": "synth:g1"}).json()
    idx = np.frombuffer(cl.get("/api/tissue_idx").content, np.int32)
    sel = np.zeros(m["n"], np.uint8); sel[:50] = 1; sel[-50:] = 2
    s = cl.post("/api/stats", content=sel.tobytes()).json()
    assert s["A"]["n"] == 50 and len(s["B"]["proc"]["mean"]) == len(m["proc_wn"])
    sp = cl.get(f"/api/spectrum/{int(idx[10])}").json()
    assert "proc" in sp and "amide1_shift" in sp["values"]
    sam = np.frombuffer(cl.post("/api/layer_dynamic", json={"kind": "sam", "pixel": int(idx[10])}).content, np.float32)
    assert sam[10] < 0.1


def test_remote_clients_refused():
    from starlette.testclient import TestClient as TC
    cl = TC(create_app([]), client=("10.0.0.5", 1234))
    assert cl.get("/api/cubes").status_code == 403


def test_pcuk_adapter_reads_mask_annotations_and_he(tmp_path):
    import h5py
    from PIL import Image
    from explorer.adapters import pcuk
    H = W = 16
    wn = np.linspace(949, 3850, 50).astype(np.float32)
    np.save(tmp_path / "wavenumbers_raw.npy", wn)
    with h5py.File(tmp_path / "s1_c001_raw.h5", "w") as f:
        f["spectra"] = np.random.rand(H, W, 50).astype(np.float32)
        f["mask"] = np.ones((11, 13))                    # wrong shape, as in the real files
    m = np.zeros((H, W), bool); m[2:14, 2:14] = True
    with h5py.File(tmp_path / "s1_c001.h5", "w") as f:
        f["mask"] = m
    ann = np.full((H, W, 3), 90, np.uint8); ann[3:6, 3:6] = (255, 0, 0); ann[8:12, 8:12] = (0, 128, 0)
    Image.fromarray(ann).save(tmp_path / "s1_c001_annotations.png")
    Image.fromarray(np.full((128, 128, 3), 200, np.uint8)).save(tmp_path / "s1_c001_he.png")
    (tmp_path / "pcuk_classes.json").write_text('{"#ff0000": "epithelium"}')
    found = pcuk.discover(tmp_path)
    c = found[0][2]()
    assert c.mask.sum() == 144 and c.rgb.shape == (H, W, 3)
    assert c.label_names == ["#008000", "epithelium"]
    assert (c.labels == 1).sum() == 9 and (c.labels == 0).sum() == 16


def test_investigations_run_on_synthetic():
    cl = TestClient(create_app([]))
    cl.post("/api/load", json={"id": "synth:g0"})
    for iid in ("edge", "errors", "scatter", "domain"):
        r = cl.post(f"/api/investigate/{iid}")
        assert r.status_code == 200, (iid, r.text[:300])
        j = r.json()
        assert j["verdict"] and "numbers" in j
    edge = cl.post("/api/investigate/edge").json()
    # synthetic scatter lives at edges: positive control fires, interior quieter
    assert edge["controls"]["positive"] and edge["controls"]["negative"]
    sel = np.array(edge["selection"], np.uint8)
    assert (sel == 1).sum() == (sel == 2).sum() > 50          # edge-matched groups
    cmp = cl.post("/api/compare", content=sel.tobytes()).json()
    assert cmp["edge_ks_p"] > 0.05 and len(cmp["top"]) > 0
    rep = cl.get("/api/report").text
    assert "Investigation: edge" in rep


def test_compare_identical_groups_has_ci_covering_zero():
    from explorer import analysis
    rng = np.random.default_rng(0)
    X = rng.normal(size=(4000, 30)); idx = np.arange(4000); sel = np.where(rng.random(4000) < .5, 1, 2).astype(np.uint8)
    out = analysis.compare(X, np.linspace(1000, 1800, 30), sel, analysis.block_ids(idx, 64))
    lo, hi = np.array(out["lo"]), np.array(out["hi"])
    assert ((lo <= 0) & (hi >= 0)).mean() > 0.85                # negative control
