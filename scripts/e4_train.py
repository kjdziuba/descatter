"""Train the two-view model on simulations (E4).

    python -m scripts.e4_train --run-id smoke_two --smoke --arm two       # CPU, a few min
    python -m scripts.e4_train --run-id timing --device cuda --timing     # 5 min at most
    python -m scripts.e4_train --run-id a_two_s0 --device cuda --arm two --seed 0 --steps N

Arms are described in `twoview.simulate`. There is no model selection: the
result is the network at the last step. On a GPU it takes the rat-lung lock and
stops if that is held (CLAUDE.md, Guardrails). The verdict is
`scripts/e4_verdict.py`; the plan is docs/EXPERIMENTS.md, E4.
Checkpoints go to ~/descatter_runs/<run_id>/, small results to results/e4/.
"""

from __future__ import annotations

import argparse
import fcntl
import json
import time
from pathlib import Path

import torch

from descatter import physics as ph
from descatter import twoview as tv
from descatter.provenance import Run

FULL = dict(cfg={}, batch=512, steps=60_000, pool=200_000, refresh=5_000, lr=3e-4, rebuild=0.1)
SMOKE = dict(cfg=dict(d_model=96, layers=2, heads=4, d_ff=192), batch=128, steps=1_000,
             pool=12_000, refresh=0, lr=1e-3, rebuild=0.0)


#: one gate per stress; the other two correlations are reported only
STRESSES = {"clean": tv.Stress(), "size_spread": tv.Stress(spread=0.10),
            "fringe": tv.Stress(fringe=0.03), "misregistered": tv.Stress(neighbour=0.95),
            "misregistered_090": tv.Stress(neighbour=0.90),
            "misregistered_098": tv.Stress(neighbour=0.98)}
HOURS_PER_RUN = 2.6          # 3 seeds, 8 h per arm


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


def pool(phys, n, seed, arm, stress=tv.Stress(), chunk=2048):
    gen = torch.Generator(phys.nu.device).manual_seed(seed)
    parts = [tv.simulate(phys, min(chunk, n - i), gen, arm, stress) for i in range(0, n, chunk)]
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
    ap.add_argument("--arm", choices=tv.ARMS, default="two")
    ap.add_argument("--steps", type=int, help="override, the same for every arm")
    ap.add_argument("--timing", action="store_true", help="time the full settings and stop")
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()
    c = dict(SMOKE if args.smoke else FULL)
    if args.steps:
        c["steps"] = args.steps
    lock = gpu_lock() if args.device.startswith("cuda") else None
    with Run("e4", args.run_id, config={**c, **vars(args)}, seeds={"train": args.seed}) as run:
        torch.manual_seed(args.seed)
        nu = ph.wavenumber_grid()
        phys = tv.TwoViewPhysics(nu).to(args.device)
        net = tv.TwoViewNet(nu, tv.Config(**c["cfg"])).to(args.device)
        run.notes["parameters"] = sum(p.numel() for p in net.parameters())
        test = pool(phys, 2_000, 10_000 + args.seed, args.arm)      # never trained on
        t_pool = time.perf_counter()
        train = pool(phys, c["pool"], 20_000 + args.seed, args.arm)
        t_pool = time.perf_counter() - t_pool
        net.fit_components(train["y"][:20_000])
        wax = (phys.nu >= 1340) & (phys.nu <= 1490)
        opt = torch.optim.AdamW(net.parameters(), lr=c["lr"], weight_decay=1e-2)
        sched = torch.optim.lr_scheduler.OneCycleLR(opt, c["lr"], c["steps"], pct_start=0.1)
        hist = []
        for step in range(1, c["steps"] + 1):
            if c["refresh"] and step % c["refresh"] == 0:
                train = pool(phys, c["pool"], 20_000 + args.seed + 7919 * step, args.arm)
            i = torch.randint(len(train["y"]), (c["batch"],), device=args.device)
            y, o = train["y"][i], train["optics"][i]
            mean, log_sd = net(y, o)
            loss = tv.state_loss(mean, log_sd, train["state"][i])
            if c["rebuild"]:
                j = slice(0, 64)                      # the Mie series is the slow part
                rb, _ = tv.rebuild_loss(phys, mean[j], o[j], y[j], train["sigma"][i][j], wax,
                                        args.arm)
                loss = loss + c["rebuild"] * rb
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
            opt.step()
            sched.step()
            if args.timing and step in (20, 120):
                if args.device.startswith("cuda"):
                    torch.cuda.synchronize()
                if step == 20:
                    t0 = time.perf_counter()
                    continue
                per = (time.perf_counter() - t0) / 100
                per_all = per + t_pool / c["refresh"]
                run.notes["timing"] = {"s_per_step": per, "s_per_pool": t_pool, "steps_that_fit":
                                       min(FULL["steps"], int(3600 * HOURS_PER_RUN / per_all))}
                print(json.dumps(run.notes["timing"]))
                return
            if step % (c["steps"] // (4 if args.smoke else 20)) == 0:
                hist.append({"step": step, "train_loss": float(loss), **evaluate(net, test)})
                print(json.dumps(hist[-1]), flush=True)
        prior = float(100 * ((test["state"][:, 0] - tv.PRIOR_MEAN[0]).exp() - 1).abs().median())
        final = {}
        for name, st in STRESSES.items():
            if st != tv.Stress() and args.arm != "two" and not st.spread:
                continue                      # these two only touch the QCL spectrum
            final[name] = evaluate(net, pool(phys, 2_000, 10_000 + args.seed, args.arm, st))
        (run.dir / "metrics.json").write_text(json.dumps(
            {"arm": args.arm, "seed": args.seed, "steps": c["steps"], "final": final, "history": hist, "radius_err_pct_median_if_always_guessing_the_mean": prior},
            indent=1) + "\n")
        ck = Path.home() / "descatter_runs" / args.run_id
        ck.mkdir(parents=True, exist_ok=True)
        torch.save({"net": net.state_dict(), "config": c}, ck / "model.pt")
    del lock


if __name__ == "__main__":
    main()
