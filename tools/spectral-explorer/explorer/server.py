"""Local-only FastAPI backend. Binds to 127.0.0.1; nothing leaves the machine.

Run:  python -m explorer.server --data ~/Projects/explorer_data [--data /Volumes/gardner/...]
"""
from __future__ import annotations

import argparse
import json
import os
import threading
import time
from collections import OrderedDict
from pathlib import Path

import numpy as np
import uvicorn
from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import analysis, classify, investigations, layers
from .adapters import discover
from .cube import Cube
from .preprocess import Settings, run
from .provenance import SessionLog

WEB = Path(__file__).resolve().parents[1] / "web" / "dist"
CSP = ("default-src 'self'; img-src 'self' blob: data:; font-src 'self' data:; style-src 'self' 'unsafe-inline'; "
       "script-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")


def f32(a: np.ndarray, **headers) -> Response:
    a = np.ascontiguousarray(a, dtype=np.float32)
    return Response(a.tobytes(), media_type="application/octet-stream",
                    headers={"X-Shape": ",".join(map(str, a.shape)), **headers})


class State:
    def __init__(self, roots: list[Path]):
        self.roots = roots
        self.registry = discover(roots)
        self.cache: OrderedDict[str, Cube] = OrderedDict()
        self.lock = threading.Lock()
        self.log = SessionLog()
        self.cube: Cube | None = None
        self.settings = Settings()
        self.res = None
        self.pca: layers.FrozenPCA | None = None
        self.layers: dict[str, np.ndarray] = {}
        self.layer_info: dict[str, str] = {}
        self.fitted: classify.Fitted | None = None
        self.snapshot: dict | None = None
        self.class_names: list[str] = []
        self._gather_key, self._gather = None, []

    # ---- cubes -------------------------------------------------------------
    def get(self, cid: str) -> Cube:
        if cid in self.cache:
            self.cache.move_to_end(cid)
            return self.cache[cid]
        if cid not in self.registry:
            raise HTTPException(404, f"unknown cube {cid}")
        cube = self.registry[cid][1]()
        self.cache[cid] = cube
        while len(self.cache) > 4:
            self.cache.popitem(last=False)
        return cube

    # ---- layers ------------------------------------------------------------
    def put(self, name: str, v: np.ndarray, info: str) -> None:
        self.layers[name] = np.asarray(v, np.float32)
        self.layer_info[name] = info

    def recompute(self) -> dict:
        c, s = self.cube, self.settings
        t0 = time.perf_counter()
        self.res = r = run(c.tissue_spectra(), c.wn, s, c.default_cut)
        t1 = time.perf_counter()
        for k in [k for k in self.layers if not k.startswith("label") and not k.startswith("model")]:
            del self.layers[k]
            self.layer_info.pop(k, None)
        if self.pca is None or self.pca.n_features != r.X.shape[1]:
            self.pca = layers.FrozenPCA(r.X)
            self.log.write("pca_fit", cube=c.id, settings=s.to_dict(),
                           explained=self.pca.explained.tolist())
        Z = self.pca.transform(r.X)
        for i in range(Z.shape[1]):
            self.put(f"PC{i+1}", Z[:, i],
                     f"Frozen PCA ({100*self.pca.explained[i]:.1f}% var at fit time)")
        for k, v in r.coef.items():
            self.put(k, v, "EMSC coefficient, per pixel")
        self.put("amide1_pos_raw", layers.peak_position(r.absorb, r.wn), "Amide I peak, raw absorbance (cm-1)")
        if r.corrected is not None:
            self.put("amide1_pos_emsc", layers.peak_position(r.corrected, r.wn),
                     "Amide I peak after EMSC (cm-1)")
            self.put("amide1_shift", self.layers["amide1_pos_emsc"] - self.layers["amide1_pos_raw"],
                     "EMSC minus raw Amide I position (cm-1). Structure at edges = scatter")
        self.put("area_amide1_raw", layers.area(r.absorb, r.wn, 1600, 1700), "Raw area 1600-1700")
        self.put("edge_distance", layers.edge_distance(c.mask, c.tissue_idx), "Pixels to nearest non-tissue")
        self.put("tissue_density", layers.tissue_density(c.mask, c.tissue_idx), "Fraction of tissue in a 9×9 px window (1 = no air nearby)")
        self.put("sam_to_mean", layers.spectral_angle(r.X, r.X.mean(0)), "Spectral angle to mean processed spectrum (deg)")
        if self.fitted is not None:
            self._predict()
        if self.snapshot is not None:
            self._diff()
        dt = {"preprocess_s": round(t1 - t0, 3), "total_s": round(time.perf_counter() - t0, 3)}
        self.log.write("view_settings", cube=c.id, settings=s.to_dict(), timing=dt)
        return dt

    def name(self, k: int) -> str:
        k = int(k)
        return self.class_names[k] if 0 <= k < len(self.class_names) else str(k)

    # ---- multi-cube helpers ---------------------------------------------------
    def siblings(self) -> list[Cube]:
        """Other cubes from the same adapter on the same channel grid."""
        c = self.cube
        out = []
        for cid in self.registry:
            if cid == c.id or cid.split(":")[0] != c.id.split(":")[0]:
                continue
            o = self.get(cid)
            if len(o.wn) == len(c.wn) and np.allclose(o.wn, c.wn):
                out.append(o)
        return out

    def gather(self, settings: Settings | None = None) -> list[dict]:
        """Current cube + siblings, all preprocessed with the same settings and
        the current cube's EMSC reference. Cached per settings."""
        s = settings or self.settings
        key = (self.cube.id, json.dumps(s.to_dict(), sort_keys=True))
        if self._gather_key == key:
            return self._gather
        cur = self.res if settings is None else run(self.cube.tissue_spectra(), self.cube.wn, s, self.cube.default_cut)
        items = [{"cube": self.cube, "res": cur}]
        for o in self.siblings():
            items.append({"cube": o, "res": run(o.tissue_spectra(), o.wn, s, o.default_cut, ref_override=cur.ref)})
        for it in items:
            c = it["cube"]
            it["y"] = c.labels.ravel()[c.tissue_idx] if c.labels is not None else np.full(len(c.tissue_idx), -1)
            it["edge"] = layers.edge_distance(c.mask, c.tissue_idx)
            it["density"] = layers.tissue_density(c.mask, c.tissue_idx)
        self._gather_key, self._gather = key, items
        return items

    def train(self, settings: Settings | None = None, features=None) -> classify.Fitted:
        """Quick classifier, validated on the current cube's group (slide/core),
        trained on every labelled sibling from other groups. `features(item)`
        can replace the spectra (used for null models)."""
        c = self.cube
        if c.labels is None:
            raise ValueError("this cube has no labels")
        items = self.gather(settings)
        feat = features or (lambda it: it["res"].X)
        others = [it for it in items[1:] if it["cube"].group != c.group and (it["y"] >= 0).any()]
        if others:
            Xs = [feat(items[0])] + [feat(it) for it in others]
            ys = [items[0]["y"]] + [it["y"] for it in others]
            tm = [np.zeros(len(Xs[0]), bool)] + [np.ones(len(x), bool) for x in Xs[1:]]
            groups = sorted({it["cube"].group for it in others})
            split = f"train on {len(others)} cube(s) from group(s) {groups}, validate on group {c.group} ({c.id})"
        else:
            H, W = c.shape
            Xs, ys = [feat(items[0])], [items[0]["y"]]
            tm = [classify.block_split(H, W, c.tissue_idx)]
            split = "single cube: 32 px checkerboard block split (spatially correlated, optimistic)"
        X, y, tm = np.concatenate(Xs), np.concatenate(ys), np.concatenate(tm)
        f = classify.fit(X, y, tm, split, n_pc=min(20, X.shape[1]))
        f.n_features_in = X.shape[1]
        if features is None and settings is None:
            self.fitted = f
            self._predict()
            if self.snapshot is not None:
                self._diff()
            self.log.write("classifier", cube=c.id, settings=self.settings.to_dict(), split=split,
                           val_macro_f1=f.val_macro_f1)
        return f

    def _predict(self) -> None:
        f = self.fitted
        if f.n_features_in != self.res.X.shape[1]:
            self.fitted = None
            return
        out = classify.predict(f, self.res.X)
        P = out["proba"]
        self.put("model_pred", out["pred"], f"Quick classifier prediction ({f.split})")
        self.put("model_entropy", layers.entropy(P), "Normalised entropy of class probabilities")
        self.put("model_margin", layers.margin(P), "Top-1 minus top-2 probability")
        self.put("model_ood", out["ood"], "Mahalanobis distance to training pixels (1 = 95th pct)")
        for j, k in enumerate(f.classes):
            self.put(f"model_p_{int(k)}", P[:, j], f"P({self.class_names[int(k)] if int(k) < len(self.class_names) else k})")

    def _diff(self) -> None:
        snap = self.snapshot
        if snap["cube"] != self.cube.id:
            return
        for k in ("model_pred",):
            if k in snap["layers"] and k in self.layers:
                self.put("ab_class_flip", (snap["layers"][k] != self.layers[k]).astype(np.float32),
                         "1 where the predicted class differs between A and B")
        if snap["Z"].shape[1] == self.pca.components.shape[0] and snap["pca_id"] == id(self.pca):
            Z = np.stack([self.layers[f"PC{i+1}"] for i in range(snap["Z"].shape[1])], 1)
            self.put("ab_latent_shift", np.linalg.norm(Z - snap["Z"], axis=1),
                     "Distance moved in the frozen PCA space between A and B")
        for k in ("amide1_pos_emsc", "emsc_b", "emsc_mie_strength", "model_entropy"):
            if k in snap["layers"] and k in self.layers:
                self.put(f"ab_delta_{k}", self.layers[k] - snap["layers"][k], f"B minus A: {k}")


def create_app(roots: list[Path], scenes: Path | None = None) -> FastAPI:
    app = FastAPI(title="Spectral explorer", docs_url=None, redoc_url=None, openapi_url=None)
    st = State(roots)
    app.state.st = st

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        host = request.client.host if request.client else ""
        if host not in ("127.0.0.1", "::1", "testclient"):
            return JSONResponse({"error": "local only"}, status_code=403)
        resp = await call_next(request)
        resp.headers["Content-Security-Policy"] = CSP
        resp.headers["X-Content-Type-Options"] = "nosniff"
        return resp

    @app.get("/api/cubes")
    def cubes():
        return [{"id": k, "label": v[0]} for k, v in st.registry.items()]

    @app.post("/api/rescan")
    def rescan():
        st.registry = discover(st.roots)
        return cubes()

    @app.post("/api/load")
    def load(body: dict = Body(...)):
        with st.lock:
            c = st.get(body["id"])
            st.cube, st.pca, st.fitted, st.snapshot = c, None, None, None
            st.layers, st.layer_info = {}, {}
            st.class_names = list(c.label_names)
            if c.labels is not None:
                st.put("label", c.labels.ravel()[c.tissue_idx].astype(np.float32), "Annotation (-1 = none)")
            if c.probs is not None:
                P = c.probs.reshape(-1, c.probs.shape[2])[c.tissue_idx]
                st.put("label_ext_entropy", layers.entropy(P), "External model: entropy")
            st.settings = Settings.from_dict({**body.get("settings", {})})
            st.settings.wn_min = max(st.settings.wn_min, float(c.wn[0]))
            st.settings.wn_max = min(st.settings.wn_max, float(c.wn[-1]))
            st.log.write("load", cube=c.id, files=c.file_hashes())
            dt = st.recompute()
            return meta(dt)

    def meta(dt=None):
        c = st.cube
        H, W = c.shape
        return {"id": c.id, "H": H, "W": W, "n": int(c.mask.sum()), "group": c.group,
                "sensor": c.sensor, "notes": c.notes, "wn_range": [float(c.wn[0]), float(c.wn[-1])],
                "default_cut": c.default_cut, "label_names": st.class_names,
                "has_rgb": c.rgb is not None, "settings": st.settings.to_dict(),
                "layers": [{"name": k, "info": st.layer_info[k]} for k in st.layers],
                "proc_wn": st.res.wn.tolist(), "timing": dt,
                "classifier": None if st.fitted is None else {
                    "split": st.fitted.split, "val_macro_f1": st.fitted.val_macro_f1,
                    "n_train": st.fitted.n_train, "n_val": st.fitted.n_val,
                    "val_f1_per_class": {st.name(k): v for k, v in (st.fitted.val_f1_per_class or {}).items()},
                    "unseen_classes": [st.name(k) for k in (st.fitted.unseen_classes or [])]},
                "snapshot": None if st.snapshot is None else st.snapshot["settings"],
                "log": str(st.log.path)}

    def need_cube():
        if st.cube is None:
            raise HTTPException(400, "load a cube first")

    @app.get("/api/meta")
    def get_meta():
        need_cube()
        return meta()

    @app.get("/api/tissue_idx")
    def tissue_idx():
        need_cube()
        return Response(st.cube.tissue_idx.astype(np.int32).tobytes(), media_type="application/octet-stream")

    @app.get("/api/rgb")
    def rgb():
        need_cube()
        if st.cube.rgb is None:
            raise HTTPException(404, "no rgb")
        return Response(np.ascontiguousarray(st.cube.rgb, np.uint8).tobytes(), media_type="application/octet-stream")

    @app.post("/api/preprocess")
    def preprocess(body: dict = Body(...)):
        need_cube()
        with st.lock:
            s = Settings.from_dict({**st.settings.to_dict(), **body})
            if s.emsc_ref.startswith("pixel:"):
                flat = int(s.emsc_ref[6:])
                rows = np.flatnonzero(st.cube.tissue_idx == flat)
                if not len(rows):
                    raise HTTPException(400, "reference pixel is not tissue")
                s.emsc_ref = f"row:{rows[0]}"
            old = st.settings
            st.settings = s
            try:
                dt = st.recompute()
            except ValueError as e:
                st.settings = old
                st.recompute()
                raise HTTPException(400, str(e))
            return meta(dt)

    @app.post("/api/refit_pca")
    def refit_pca():
        need_cube()
        with st.lock:
            st.pca, st.snapshot = None, None
            return meta(st.recompute())

    @app.get("/api/layer/{name}")
    def layer(name: str):
        need_cube()
        if name not in st.layers:
            raise HTTPException(404, name)
        return f32(st.layers[name])

    @app.post("/api/layer_dynamic")
    def layer_dynamic(body: dict = Body(...)):
        """kind: band | ratio | area | sam ; src: raw | proc"""
        need_cube()
        r = st.res
        X, wn = (r.absorb, r.wn) if body.get("src", "proc") == "raw" else (r.X, r.wn)
        k = body["kind"]
        if k == "band":
            v = layers.band(X, wn, float(body["wn"]))
        elif k == "ratio":
            v = layers.ratio(X, wn, float(body["wn1"]), float(body["wn2"]))
        elif k == "area":
            v = layers.area(X, wn, float(body["lo"]), float(body["hi"]))
        elif k == "sam":
            rows = np.flatnonzero(st.cube.tissue_idx == int(body["pixel"]))
            if not len(rows):
                raise HTTPException(400, "not a tissue pixel")
            v = layers.spectral_angle(X, X[rows[0]])
        else:
            raise HTTPException(400, f"unknown kind {k}")
        return f32(v)

    @app.get("/api/spectrum/{flat}")
    def spectrum(flat: int):
        need_cube()
        c, r = st.cube, st.res
        H, W = c.shape
        if not 0 <= flat < H * W:
            raise HTTPException(400, "out of range")
        out = {"raw_wn": c.wn.tolist(), "raw": c.spectra.reshape(-1, len(c.wn))[flat].tolist()}
        rows = np.flatnonzero(c.tissue_idx == flat)
        if len(rows):
            i = rows[0]
            out["proc"] = r.X[i].tolist()
            out["absorb"] = r.absorb[i].tolist()
            if r.corrected is not None:
                out["corrected"] = np.nan_to_num(r.corrected[i]).tolist()
            out["values"] = {k: float(v[i]) for k, v in st.layers.items()}
        return out

    @app.post("/api/stats")
    async def stats(request: Request):
        """Body: Uint8 per tissue pixel (0 none, 1 = set A, 2 = set B)."""
        need_cube()
        sel = np.frombuffer(await request.body(), np.uint8)
        r = st.res
        if len(sel) != len(r.X):
            raise HTTPException(400, "selection length mismatch")
        out = {}
        for g, key in ((1, "A"), (2, "B")):
            m = sel == g
            if m.sum() == 0:
                continue
            d = {"n": int(m.sum())}
            for src, X in (("proc", r.X), ("absorb", r.absorb)):
                d[src] = {"mean": np.nanmean(X[m], 0).tolist(), "sd": np.nanstd(X[m], 0).tolist()}
            d["layers"] = {k: [float(np.nanmean(v[m])), float(np.nanstd(v[m]))] for k, v in st.layers.items()}
            out[key] = d
        return out

    @app.post("/api/classify")
    def train(body: dict = Body(default={})):
        need_cube()
        with st.lock:
            try:
                st.train()
            except ValueError as e:
                raise HTTPException(400, str(e))
            return meta()

    @app.post("/api/snapshot")
    def snapshot():
        need_cube()
        with st.lock:
            Z = np.stack([st.layers[f"PC{i+1}"] for i in range(st.pca.components.shape[0])], 1)
            st.snapshot = {"cube": st.cube.id, "settings": st.settings.to_dict(), "Z": Z,
                           "pca_id": id(st.pca), "layers": {k: v.copy() for k, v in st.layers.items()}}
            st.log.write("snapshot_A", cube=st.cube.id, settings=st.settings.to_dict())
            return meta()

    @app.post("/api/clear_snapshot")
    def clear_snapshot():
        need_cube()
        with st.lock:
            st.snapshot = None
            for k in [k for k in st.layers if k.startswith("ab_")]:
                del st.layers[k]
            return meta()

    @app.get("/api/log")
    def log():
        return st.log.read()

    async def read_sel(request: Request) -> np.ndarray:
        sel = np.frombuffer(await request.body(), np.uint8)
        if len(sel) != len(st.res.X):
            raise HTTPException(400, "selection length mismatch")
        return sel

    @app.post("/api/compare")
    async def compare(request: Request, src: str = "proc"):
        need_cube()
        sel = await read_sel(request)
        r = st.res
        X = r.X if src == "proc" else r.absorb
        try:
            out = analysis.compare(X, r.wn, sel, analysis.block_ids(st.cube.tissue_idx, st.cube.shape[1]))
        except ValueError as e:
            raise HTTPException(400, str(e))
        out["layers"] = {}
        for k, v in st.layers.items():
            a, b = v[sel == 1], v[sel == 2]
            out["layers"][k] = [float(np.nanmean(a)), float(np.nanmean(b))]
        e = st.layers["edge_distance"]
        out["edge_ks_p"] = analysis.ks_p(e[sel == 1], e[sel == 2])
        if "label" in st.layers:
            lab = st.layers["label"]
            out["composition"] = {g: {st.name(int(k)): int(n) for k, n in zip(*np.unique(lab[sel == gi], return_counts=True)) if k >= 0}
                                  for g, gi in (("A", 1), ("B", 2))}
        return out

    @app.post("/api/match_edge")
    async def match_edge(request: Request):
        need_cube()
        sel = await read_sel(request)
        out = analysis.match_on(st.layers["edge_distance"], sel)
        return Response(out.tobytes(), media_type="application/octet-stream")

    @app.get("/api/investigations")
    def list_inv():
        return [{"id": k, "doc": (f.__doc__ or "").strip()} for k, f in investigations.REGISTRY.items()]

    @app.post("/api/investigate/{iid}")
    def investigate(iid: str):
        need_cube()
        if iid not in investigations.REGISTRY:
            raise HTTPException(404, iid)
        with st.lock:
            t0 = time.perf_counter()
            try:
                res = investigations.REGISTRY[iid](st)
            except ValueError as e:
                raise HTTPException(400, str(e))
            res["seconds"] = round(time.perf_counter() - t0, 2)
            st.log.write("investigation", id=iid, cube=st.cube.id, settings=st.settings.to_dict(),
                         numbers=res["numbers"], verdict=res["verdict"])
            res["meta"] = meta()
            return res

    @app.post("/api/note")
    def note(body: dict = Body(...)):
        need_cube()
        return st.log.write("note", cube=st.cube.id, settings=st.settings.to_dict(),
                            title=body.get("title", ""), text=body.get("text", ""), data=body.get("data"))

    @app.get("/api/report")
    def report():
        """Markdown report of investigations and saved notes in this session."""
        lines = ["# Spectral explorer session report", "", f"Log file: `{st.log.path}`",
                 f"Code: git {st.log.git.get('commit')} (dirty: {st.log.git.get('dirty')})", ""]
        for r in st.log.read():
            if r["event"] in ("investigation", "note"):
                head = r.get("title") or f"Investigation: {r.get('id')}"
                lines += [f"## {head}", "", f"*{r['t']} · {r.get('cube')}*", "",
                          r.get("verdict") or r.get("text") or "", ""]
                if r.get("numbers"):
                    lines += ["```json", json.dumps(r["numbers"], indent=1, default=str)[:3000], "```", ""]
                s = r.get("settings") or {}
                lines += [f"Settings: `{json.dumps(s, default=str)}`", ""]
        return Response("\n".join(lines), media_type="text/markdown")

    if scenes is not None and Path(scenes).is_dir():
        app.mount("/scenes-data", StaticFiles(directory=scenes), name="scenes-data")

    if WEB.exists():
        app.mount("/assets", StaticFiles(directory=WEB / "assets"), name="assets")

        @app.get("/scenes")
        def scenes_page():
            return FileResponse(WEB / "scenes.html")

        @app.get("/")
        def index():
            return FileResponse(WEB / "index.html")

    return app


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data", action="append", default=[],
                    help="folder to scan for cubes (repeatable). Default: $EXPLORER_DATA or ~/Projects/explorer_data")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--scenes", default=None, help="folder written by python -m explorer.scenes; served at /scenes")
    a = ap.parse_args()
    roots = [Path(p).expanduser() for p in (a.data or os.environ.get("EXPLORER_DATA", "~/Projects/explorer_data").split(os.pathsep))]
    os.environ.setdefault("OMP_NUM_THREADS", "8")
    print(f"Spectral explorer on http://127.0.0.1:{a.port}  (data: {', '.join(map(str, roots))})")
    scenes = Path(a.scenes).expanduser() if a.scenes else None
    if scenes:
        print(f"Visual scenes on http://127.0.0.1:{a.port}/scenes  (from {scenes})")
    uvicorn.run(create_app(roots, scenes), host="127.0.0.1", port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
