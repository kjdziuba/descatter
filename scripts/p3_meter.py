"""P3: train the S0 corrector, make labelled bags of wrong worlds, test the meter.

    python -m scripts.p3_meter corrector --run-dir DIR [--n 240000 --epochs 20]
    python -m scripts.p3_meter bags      --run-dir DIR [--per-family 300]
    python -m scripts.p3_meter smoke     --run-dir DIR

``smoke`` is in-distribution (every error family is in training) and runs the
controls. It never trains with a family left out: that is the registered test
(docs/EXPERIMENTS.md, "P3") and needs Chris's approval first.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import torch
import torch.multiprocessing as mp

from descatter import meter as mt
from descatter import worlds as wd
from descatter.provenance import Run

BAG = 64
WORKERS = 4
FAMS = ("none", *wd.FAMILIES)


def _init():
    torch.set_num_threads(1)


def _render_job(job):
    th, world, seed = job
    rng = None if seed is None else np.random.default_rng(seed)
    return wd.observe(th, world, rng) if rng is not None else wd.render(th, world)


def par_render(pool, jobs):
    return list(pool.imap(_render_job, jobs, chunksize=1))


def s0_render(pool):
    def f(th):
        return torch.cat(par_render(pool, [(t, wd.World(), None) for t in th.split(512)]))
    return f


# --------------------------------------------------------------------------
def train_stage(stage, y, z_true, z=None, r=None, epochs=20, bs=512, lr=1e-3, seed=0):
    torch.manual_seed(seed)
    stage.mu.copy_(y.mean(0))
    stage.sd.copy_(y.std(0))
    opt = torch.optim.AdamW(stage.parameters(), lr, weight_decay=1e-4)
    n = len(y) // bs
    sch = torch.optim.lr_scheduler.OneCycleLR(opt, lr, total_steps=epochs * n, pct_start=0.1)
    for _ in range(epochs):
        for i in torch.randperm(len(y))[: n * bs].view(-1, bs):
            m, lv = stage(y[i], None if z is None else z[i], None if r is None else r[i])
            loss = mt.gaussian_nll(m, lv, z_true[i])
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(stage.parameters(), 1.0)
            opt.step()
            sch.step()
    return stage.eval()


def cmd_corrector(a, pool):
    rng = np.random.default_rng(a.seed)
    n_val = 64 * BAG
    th = wd.sample_latents((a.n + n_val) // BAG, BAG, rng).reshape(-1, mt.L)
    t0 = time.time()
    y = torch.cat(par_render(pool, [(t, wd.World(), 10_000 + i)
                                    for i, t in enumerate(th.split(512))]))
    print(f"simulated {len(y)} in {time.time()-t0:.0f} s", flush=True)
    zt = mt.to_unit(th)
    tr, va = slice(0, a.n), slice(a.n, None)
    render = s0_render(pool)
    stages, z, r, log = [], None, None, []
    for k in range(3):
        s = train_stage(mt.Stage(k > 0), y[tr], zt[tr],
                        None if z is None else z[tr], None if r is None else r[tr],
                        epochs=a.epochs, seed=a.seed + k)
        stages.append(s)
        with torch.no_grad():
            z = torch.cat([s(*b)[0] for b in (zip(y.split(4096)) if k == 0 else
                           zip(y.split(4096), z.split(4096), r.split(4096)))]).clamp(0, 1)
        r = (y.double() - render(mt.from_unit(z))).float()
        log.append({"stage": k, "minutes": (time.time() - t0) / 60,
                    "f_beta_rmse_train": float((z[tr] - zt[tr])[:, 0].pow(2).mean().sqrt()),
                    "f_beta_rmse_val": float((z[va] - zt[va])[:, 0].pow(2).mean().sqrt()),
                    "a_um_rmse_val": float((z[va] - zt[va])[:, 1].pow(2).mean().sqrt() * 5),
                    "misfit_sigma_val": float((r[va] / wd.SIGMA).pow(2).mean().sqrt())})
        print(log[-1], flush=True)
    torch.save({"stages": [s.state_dict() for s in stages], "log": log},
               a.run_dir / "corrector.pt")
    return {"log": log, "params": [mt.n_params(s) for s in stages]}


def load_corrector(run_dir):
    ck = torch.load(run_dir / "corrector.pt")
    stages = [mt.Stage(k > 0) for k in range(3)]
    for s, d in zip(stages, ck["stages"]):
        s.load_state_dict(d)
        s.eval()
    return stages


# --------------------------------------------------------------------------
def make_bags(pool, stages, per_family, seed, fams=FAMS):
    rng = np.random.default_rng(seed)
    worlds = [wd.random_world(f, rng) for f in fams for _ in range(per_family)]
    th = wd.sample_latents(len(worlds), BAG, rng)
    y = torch.cat(par_render(pool, [(t, w, seed * 100_000 + i)
                                    for i, (t, w) in enumerate(zip(th, worlds))]))
    z, lv, r = mt.correct(stages, y, s0_render(pool))
    err = (z - mt.to_unit(th.reshape(-1, mt.L))).view(len(worlds), BAG, mt.L)
    x = mt.tokens(y, z, lv, r, stages[0].mu, stages[0].sd).view(len(worlds), BAG, -1)
    return {"x": x, "err": err, "misfit": (r / wd.SIGMA).pow(2).mean(-1).view(-1, BAG),
            "sd_claimed": torch.exp(0.5 * lv[:, 0]).view(-1, BAG),
            "family": torch.tensor([FAMS.index(w.family) for w in worlds]),
            "level": torch.tensor([w.level for w in worlds]),
            "sign": torch.tensor([w.sign for w in worlds])}


def cmd_bags(a, pool):
    stages = load_corrector(a.run_dir)
    out = {}
    for name, n, seed in (("train", a.per_family, 1), ("test", a.per_family * 2 // 5, 2)):
        t0 = time.time()
        d = make_bags(pool, stages, n, seed)
        torch.save(d, a.run_dir / f"bags_{name}.pt")
        out[name] = {"bags": len(d["x"]), "seconds": time.time() - t0}
        print(name, out[name], flush=True)
    return out


# --------------------------------------------------------------------------
def scores(d, ref):
    """Scalar label-free scores for baselines B1-B3 (larger = worse)."""
    f = torch.cat([d["x"].mean(1), d["x"].std(1)], -1)
    g = torch.cat([ref["x"].mean(1), ref["x"].std(1)], -1)
    return {"claimed_sd": d["sd_claimed"].pow(2).mean(1).sqrt(),
            "misfit": d["misfit"].median(1).values.log(),
            "shift": ((f - g.mean(0)) / g.std(0).clamp_min(1e-3)).pow(2).mean(1).log()}


def target(d, r0):
    """log2 of the bag's f_beta RMSE over the corrector's RMSE on S0."""
    return torch.log2(d["err"][..., 0].pow(2).mean(1).sqrt() / r0)


def token_target(d, r0):
    return torch.log2(d["err"][..., 0].abs() / r0 + 0.1)


def evaluate(pred, t, none, big):
    """MAE and rank skill, plus detection at 5 % false alarms on S0 bags."""
    thr = pred[none].quantile(0.95)
    return {"mae_log2": float((pred - t).abs().mean()), "spearman": mt.spearman(pred, t),
            "detect_2x_at_5pct_fpr": float((pred[big] > thr).float().mean())}


def cmd_smoke(a, pool):
    torch.set_num_threads(4)
    tr, te = (torch.load(a.run_dir / f"bags_{n}.pt") for n in ("train", "test"))
    none = tr["family"] == 0
    r0 = float(tr["err"][none][..., 0].pow(2).mean().sqrt())
    t, tt = target(tr, r0), target(te, r0)
    te_none, big = te["family"] == 0, tt > 1
    rep = {"r0_f_beta_rmse": r0, "bags_2x_worse": float(big.float().mean())}

    by = {}
    for k, f in enumerate(FAMS):
        rows = {}
        for lo, hi in ((0.0, 0.35), (0.35, 0.7), (0.7, 1.01)):
            s = (te["family"] == k) & (te["level"] > (lo if k else -1)) & (te["level"] <= hi)
            if k == 0 and lo:
                continue
            if s.any():
                rows[f"{lo}-{min(hi, 1.0)}"] = {
                    "bags": int(s.sum()), "f_beta_rmse": float(te["err"][s][..., 0].pow(2).mean().sqrt()),
                    "a_bias_um": float(te["err"][s][..., 1].mean() * 5),
                    "median_ratio": float((2 ** tt[s]).median()),
                    "misfit_rms_sigma": float(te["misfit"][s].mean().sqrt())}
        by[f] = rows
    rep["error_by_family"] = by

    preds = {"constant": torch.full_like(tt, float(t.mean()))}
    ref = {"x": tr["x"][none]}
    s_tr, s_te = scores(tr, ref), scores(te, ref)
    for k in s_tr:
        preds[k] = mt.isotonic(s_tr[k], t)(s_te[k])
    t0 = time.time()
    preds["summary_mlp"], _ = mt.predict(
        mt.fit_meter(mt.SummaryMLP(), tr["x"], t, None, a.meter_epochs, 0), te["x"])
    model = mt.ErrorMeter()
    rep["meter_params"] = mt.n_params(model)
    mt.fit_meter(model, tr["x"], t, token_target(tr, r0), a.meter_epochs, 0)
    preds["meter"], lv = mt.predict(model, te["x"])
    rep["meter_minutes"] = (time.time() - t0) / 60
    torch.save(model.state_dict(), a.run_dir / "meter_smoke.pt")
    rep["in_distribution"] = {k: evaluate(p, tt, te_none, big) for k, p in preds.items()}
    rep["meter_mae_by_family"] = {
        f: {k: float((p - tt)[te["family"] == j].abs().mean()) for k, p in preds.items()}
        for j, f in enumerate(FAMS)}
    zscore = (preds["meter"] - tt) / torch.exp(0.5 * lv)
    rep["meter_90pct_interval_coverage"] = float((zscore.abs() < 1.645).float().mean())

    # A single network trained on shuffled targets is still one smooth function of the
    # bag, so it can rank-correlate with the truth by chance (0.23 in smoke 1). What it
    # must not do is beat the constant, and its sign must be random over shuffles.
    shuf = []
    for q in range(5):
        perm = torch.randperm(len(t), generator=torch.Generator().manual_seed(q))
        net = mt.fit_meter(mt.SummaryMLP(), tr["x"], t[perm], None, a.meter_epochs, q)
        shuf.append(evaluate(mt.predict(net, te["x"])[0], tt, te_none, big))
    order = torch.randperm(BAG, generator=torch.Generator().manual_seed(0))
    p2, _ = mt.predict(model, te["x"][:, order])
    strong = big & (te["level"] > 0.7)
    thr = preds["meter"][te_none].quantile(0.95)
    rep["controls"] = {
        "negative_shuffled_mae_over_constant": [
            q["mae_log2"] / rep["in_distribution"]["constant"]["mae_log2"] for q in shuf],
        "negative_shuffled_spearman": [q["spearman"] for q in shuf],
        "positive_strong_errors_detected": float((preds["meter"][strong] > thr).float().mean()),
        "order_invariance_max_change": float((p2 - preds["meter"]).abs().max())}
    print(json.dumps(rep, indent=1))
    return rep


def main():
    p = argparse.ArgumentParser()
    p.add_argument("cmd", choices=["corrector", "bags", "smoke"])
    p.add_argument("--run-dir", type=Path, required=True)
    p.add_argument("--run-id", default="smoke")
    p.add_argument("--n", type=int, default=240_000)
    p.add_argument("--epochs", type=int, default=12)
    p.add_argument("--per-family", type=int, default=150)
    p.add_argument("--meter-epochs", type=int, default=8)
    p.add_argument("--seed", type=int, default=0)
    a = p.parse_args()
    a.run_dir.mkdir(parents=True, exist_ok=True)
    cfg = {k: str(v) for k, v in vars(a).items()}
    with Run("p3", f"{a.run_id}_{a.cmd}", config=cfg, seeds={"seed": a.seed}) as run:
        with mp.get_context("spawn").Pool(WORKERS, _init) as pool:
            rep = globals()[f"cmd_{a.cmd}"](a, pool)
        (run.dir / "report.json").write_text(json.dumps(rep, indent=2) + "\n")


if __name__ == "__main__":
    main()
