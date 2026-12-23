"""Train the two-view model on simulations (E4).

    python scripts/e4_train.py --run-id smoke_two --smoke            # CPU, a few min
    python scripts/e4_train.py --run-id smoke_twice --smoke --control
    python scripts/e4_train.py --run-id full_two --device cuda       # needs approval

``--control`` replaces the QCL spectrum by a second FTIR exposure. On a GPU it
takes the rat-lung lock and stops if that is held (CLAUDE.md, Guardrails).
Checkpoints go to ~/descatter_runs/<run_id>/, small results to results/e4/.
"""

from __future__ import annotations

import argparse
import fcntl
import json
from pathlib import Path

import numpy as np
import torch

from descatter import physics as ph
from descatter import twoview as tv
from descatter.provenance import Run

FULL = dict(cfg={}, batch=512, steps=60_000, pool=200_000, refresh=5_000, lr=3e-4, rebuild=0.1)
SMOKE = dict(cfg=dict(d_model=96, layers=2, heads=4, d_ff=192), batch=128, steps=1_000,
             pool=12_000, refresh=0, lr=1e-3, rebuild=0.0)


def gpu_lock():
    path = Path.home() / ".cache/rat_lung_gpu.lock"
    path.parent.mkdir(exist_ok=True)
    fh = open(path, "a")
    try:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit("GPU lock is held. Stopping, as CLAUDE.md asks.")
    torch.cuda.set_per_process_memory_fraction(
        min(1.0, 25 * 2**30 / torch.cuda.get_device_properties(0).total_memory))
    return fh


def pool(phys, n, seed, control, chunk=2048):
    gen = torch.Generator(phys.nu.device).manual_seed(seed)
    parts = [tv.simulate(phys, min(chunk, n - i), gen, control) for i in range(0, n, chunk)]
    return {k: torch.cat([p[k] for p in parts]) for k in parts[0]}


@torch.no_grad()
def evaluate(net, data):
    out = [net(y, o) for y, o in zip(data["y"].split(512), data["optics"].split(512))]
    mean, log_sd = (torch.cat(t).double() for t in zip(*out))
    z = (data["state"] - tv.PRIOR_MEAN.to(mean.device)) / tv.PRIOR_SD.to(mean.device)
    err, sd = mean - z, log_sd.exp()
    lna = err[:, 0] * float(tv.PRIOR_SD[0])
    return {"nll": float((0.5 * (err / sd) ** 2 + log_sd).mean()),
            "radius_err_pct_median": float(100 * (lna.exp() - 1).abs().median()),
            "radius_rmse_prior_units": float(err[:, 0].pow(2).mean().sqrt()),
            "contrast_rmse_prior_units": float(err[:, 1].pow(2).mean().sqrt()),
            "bands_rmse_prior_units": float(err[:, tv.I_BANDS].pow(2).mean().sqrt()),
            "coverage90_radius": float((err[:, 0].abs() < 1.645 * sd[:, 0]).double().mean()),
            "coverage90_bands": float((err[:, tv.I_BANDS].abs()
                                       < 1.645 * sd[:, tv.I_BANDS]).double().mean())}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--control", action="store_true")
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()
    c = SMOKE if args.smoke else FULL
    lock = gpu_lock() if args.device.startswith("cuda") else None
    with Run("e4", args.run_id, config={**c, **vars(args)}, seeds={"train": args.seed}) as run:
        torch.manual_seed(args.seed)
        nu = ph.wavenumber_grid()
        phys = tv.TwoViewPhysics(nu).to(args.device)
        net = tv.TwoViewNet(nu, tv.Config(**c["cfg"])).to(args.device)
        run.notes["parameters"] = sum(p.numel() for p in net.parameters())
        test = pool(phys, 2_000, 10_000 + args.seed, args.control)      # never trained on
        train = pool(phys, c["pool"], 20_000 + args.seed, args.control)
        net.fit_components(train["y"][:20_000])
        wax = (phys.nu >= 1340) & (phys.nu <= 1490)
        opt = torch.optim.AdamW(net.parameters(), lr=c["lr"], weight_decay=1e-2)
        sched = torch.optim.lr_scheduler.OneCycleLR(opt, c["lr"], c["steps"], pct_start=0.1)
        hist = []
        for step in range(1, c["steps"] + 1):
            if c["refresh"] and step % c["refresh"] == 0:
                train = pool(phys, c["pool"], 20_000 + args.seed + 7919 * step, args.control)
            i = torch.randint(len(train["y"]), (c["batch"],), device=args.device)
            y, o = train["y"][i], train["optics"][i]
            mean, log_sd = net(y, o)
            loss = tv.state_loss(mean, log_sd, train["state"][i])
            if c["rebuild"]:
                j = slice(0, 64)                      # the Mie series is the slow part
                rb, _ = tv.rebuild_loss(phys, mean[j], o[j], y[j], train["sigma"][i][j], wax,
                                        views=(0,) if args.control else (0, 1))
                loss = loss + c["rebuild"] * rb
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
            opt.step()
            sched.step()
            if step % (c["steps"] // (4 if args.smoke else 20)) == 0:
                hist.append({"step": step, "train_loss": float(loss), **evaluate(net, test)})
                print(json.dumps(hist[-1]), flush=True)
        prior = float(100 * ((test["state"][:, 0] - tv.PRIOR_MEAN[0]).exp() - 1).abs().median())
        (run.dir / "metrics.json").write_text(json.dumps(
            {"history": hist, "radius_err_pct_median_if_always_guessing_the_mean": prior},
            indent=1) + "\n")
        ck = Path.home() / "descatter_runs" / args.run_id
        ck.mkdir(parents=True, exist_ok=True)
        torch.save({"net": net.state_dict(), "config": c}, ck / "model.pt")
    del lock


if __name__ == "__main__":
    main()
