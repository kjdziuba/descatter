"""Explainer plots from stored results (no new runs). Mac, 2026-12-09.

Usage: python scripts/plot_explainer_figs.py <repo_root> <out_dir>
Reads results/e1e_part_b, results/e1e_part_c and results/e1d. Writes four PNGs.
"""
import json, sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

R = sys.argv[1]          # repo root
OUT = sys.argv[2]
import os; os.makedirs(OUT, exist_ok=True)
BLUE, ORANGE, AQUA, YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
TXT, TXT2, GRID = "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({"font.size": 10, "axes.edgecolor": TXT2, "axes.labelcolor": TXT,
                     "xtick.color": TXT2, "ytick.color": TXT2, "axes.grid": True,
                     "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True,
                     "axes.spines.top": False, "axes.spines.right": False,
                     "legend.frameon": False, "lines.linewidth": 2, "figure.dpi": 130})

def jl(p): return [json.loads(l) for l in open(f"{R}/{p}")]
B = jl("results/e1e_part_b/main_cases.jsonl")
C = jl("results/e1e_part_c/main_cases.jsonl")
D = json.load(open(f"{R}/results/e1d/cases.json"))["cases"]
RADII = (3.0, 3.5, 4.0)

def pick(rows, **kw):
    out = [r for r in rows if all(abs(r[k]-v) < 1e-9 if isinstance(v, float) else r.get(k) == v for k, v in kw.items())]
    assert len(out) == 1, (kw, len(out)); return out[0]

# ---------- 1. loss vs radius: ideal vs size spread vs aperture (Δ = +0.06)
fig, axs = plt.subplots(1, 3, figsize=(13, 4.2), sharey=True)
CLIP = 30
for ax, a in zip(axs, RADII):
    ideal = pick([r for r in B if r["n_m_fit"] == r["n_m_data"]], delta=0.06, a_um=a)
    P = pick([r for r in C if r["arm"] == "P"], delta=0.06, a_um=a)
    N = pick([r for r in C if r["arm"] == "N"], delta=0.06, a_um=a)
    ax.axvspan(0.9, 1.1, color="#f0f0f0", zorder=0)
    ax.axhline(2.706, color=TXT2, lw=1, ls="--")
    ax.axvline(1.0, color=TXT2, lw=1)
    for r, col, ls, mk, lab in ((ideal, BLUE, "-", "o", "ideal model (Part B)"),
                                (P, ORANGE, "--", "s", "size spread in data (Part C, P)"),
                                (N, AQUA, ":", "^", "aperture in data (Part C, N)")):
        lam = np.array(r["lambdas"]); y = np.clip(np.array(r["dchi2"]), 0, CLIP)
        ax.plot(lam, y, color=col, ls=ls, marker=mk, ms=6, label=lab)
        best = r["bias"] + 1
        ax.plot([best], [0], marker=mk, ms=11, color=col, mec="white", mew=2, clip_on=False, zorder=5)
    ax.set_title(f"true radius {a} µm", color=TXT)
    ax.set_xlabel("radius tried / true radius  (λ)")
    ax.set_xlim(0.38, 2.02); ax.set_ylim(0, CLIP)
axs[0].set_ylabel("loss above best fit, Δχ²  (clipped at 30)")
axs[1].text(1.45, 3.2, "90 % cut (Δχ² = 2.706)", color=TXT2, fontsize=8)
axs[1].text(0.905, 31, "±10 %", color=TXT2, fontsize=8)
axs[2].legend(loc="upper right", fontsize=8.5)
fig.suptitle("Loss vs radius in paraffin, contrast Δ = +0.06. Big markers on the floor = where each fit's minimum ends up",
             color=TXT, fontsize=11)
fig.tight_layout(); fig.savefig(f"{OUT}/1_loss_vs_radius.png"); plt.close(fig)

# ---------- 2. ideal-model loss curves by contrast
fig, axs = plt.subplots(1, 3, figsize=(13, 4.2), sharey=True)
cols = {-0.04: BLUE, 0.02: ORANGE, 0.06: AQUA, 0.10: YELLOW}
lss = {-0.04: "-", 0.02: "--", 0.06: "-.", 0.10: ":"}
mks = {-0.04: "o", 0.02: "s", 0.06: "^", 0.10: "D"}
for ax, a in zip(axs, RADII):
    ax.axvspan(0.9, 1.1, color="#f0f0f0", zorder=0)
    ax.axhline(2.706, color=TXT2, lw=1, ls="--")
    for d in (-0.04, 0.02, 0.06, 0.10):
        r = pick([x for x in B if x["n_m_fit"] == x["n_m_data"]], delta=d, a_um=a)
        lam = np.array(r["lambdas"]); y = np.array(r["dchi2"])
        ax.plot(lam, np.clip(y, 0, 40), color=cols[d], ls=lss[d], marker=mks[d], ms=6,
                label=f"Δ = {d:+.2f}  (SNR₁₀ {r['SNR10']:.0f})")
    ax.set_xlim(0.78, 1.37); ax.set_ylim(0, 40)
    ax.set_title(f"true radius {a} µm", color=TXT); ax.set_xlabel("radius tried / true radius  (λ)")
    ax.legend(fontsize=8, loc="upper center")
axs[0].set_ylabel("loss above best fit, Δχ²  (clipped at 40)")
fig.suptitle("Ideal model, no model error (Part B): how sharp is the loss minimum? Steeper walls = radius better pinned",
             color=TXT, fontsize=11)
fig.tight_layout(); fig.savefig(f"{OUT}/2_ideal_loss_by_contrast.png"); plt.close(fig)

# ---------- 3. misfit as a detector of a wrong radius: scatter + ROC
def roc(scores, labels):
    s = np.asarray(scores); y = np.asarray(labels, bool)
    th = np.r_[np.inf, np.sort(s)[::-1]]
    tpr = [((s >= t) & y).sum() / y.sum() for t in th]
    fpr = [((s >= t) & ~y).sum() / (~y).sum() for t in th]
    auc = np.trapezoid(tpr, fpr)
    return np.array(fpr), np.array(tpr), auc

air_b = np.array([abs(c["bias"]) for c in D]); air_d = np.array([c["delta"] for c in D])
par_b = np.array([abs(c["bias"]) for c in C]); par_d = np.array([c["misfit_delta"] for c in C])
fig, (a1, a2) = plt.subplots(1, 2, figsize=(13, 4.8), gridspec_kw={"width_ratios": [1.5, 1]})
a1.axvline(10, color=TXT2, lw=1, ls="--"); a1.axhline(50.3, color=BLUE, lw=1, ls=":")
a1.axhline(45.8, color=ORANGE, lw=1, ls=":")
a1.scatter(air_b*100, air_d, s=60, color=BLUE, marker="o", edgecolor="white", lw=1.5, label=f"air, E1d ({len(D)} fits)", zorder=3)
a1.scatter(par_b*100, par_d, s=60, color=ORANGE, marker="s", edgecolor="white", lw=1.5, label=f"paraffin, E1e Part C ({len(C)} fits)", zorder=3)
a1.set_yscale("log"); a1.set_xlim(-2, 62); a1.set_ylim(5e-3, 2e6)
a1.set_xlabel("radius error |b|, %"); a1.set_ylabel("misfit δ = loss left at best fit (log)")
a1.text(1, 4e5, "ROBUST\n(radius OK)", color=TXT2, fontsize=9)
a1.text(40, 4e5, "FLAGGED\n(wrong, and the fit shows it)", color=TXT2, fontsize=9)
a1.text(40, 0.02, "SILENT\n(wrong, looks fine): empty", color=TXT2, fontsize=9)
a1.text(52, 62, "δ_crit air 50.3", color=BLUE, fontsize=8); a1.text(52, 25, "δ_crit wax 45.8", color=ORANGE, fontsize=8)
a1.legend(loc="center left", bbox_to_anchor=(0.2, 0.3), fontsize=8.5)
a1.set_title("Every model-error fit: how wrong vs how bad the fit looks", color=TXT)
for b_, d_, col, mk, lab in ((air_b, air_d, BLUE, "o", "air (E1d)"), (par_b, par_d, ORANGE, "s", "paraffin (Part C)")):
    f, t, auc = roc(d_, b_ > 0.10)
    a2.plot(f, t, color=col, marker=mk, ms=5, drawstyle="steps-post",
            label=f"{lab}: AUC {auc:.2f}  ({(b_>0.10).sum()} bad / {(b_<=0.10).sum()} good)")
a2.plot([0, 1], [0, 1], color=TXT2, lw=1, ls="--", label="chance")
a2.set_xlim(-0.02, 1.02); a2.set_ylim(-0.02, 1.02); a2.set_aspect("equal")
a2.set_xlabel("false-positive rate (good radius flagged)"); a2.set_ylabel("true-positive rate (bad radius flagged)")
a2.set_title("ROC: misfit δ as a score for 'radius > 10 % off'", color=TXT)
a2.legend(loc="lower right", fontsize=8)
fig.tight_layout(); fig.savefig(f"{OUT}/3_misfit_as_detector_roc.png"); plt.close(fig)

# ---------- 4. parameter leakage (Part C): do the other fitted params stay right?
truth = {"amplitude": 1.0, "phi": 0.2, "f_beta": 0.1}
rows = []
for c in C:
    p = c["best_refit"]["params"]
    rows.append((c["arm"], c["delta"], c["a_um"], c["bias"]*100,
                 (p["n_inf"] - (1.44 + c["delta"])), (p["f_beta"] - 0.1),
                 p["amplitude"]/1.0, p["phi"]/0.2))
rows = np.array([r[3:] for r in rows]), [r[0] for r in rows]
vals, arms = rows
titles = ["radius error b, %", "n∞ error (fitted − true)", "f_β error (fitted − true)",
          "amplitude, fitted / true", "φ, fitted / true"]
refs = [0, 0, 0, 1, 1]
fig, axs = plt.subplots(1, 5, figsize=(14, 3.2), sharey=True)
for j, ax in enumerate(axs):
    ax.axvline(refs[j], color=TXT2, lw=1)
    for k, (arm, col, mk, yy) in enumerate((("P", ORANGE, "s", 1), ("N", AQUA, "^", 0))):
        x = vals[[i for i, a in enumerate(arms) if a == arm], j]
        jit = np.linspace(-0.18, 0.18, len(x))
        ax.scatter(x, yy + jit, s=50, color=col, marker=mk, edgecolor="white", lw=1.2, zorder=3)
    ax.set_title(titles[j], color=TXT, fontsize=9.5); ax.set_ylim(-0.6, 1.6)
axs[0].set_yticks([0, 1]); axs[0].set_yticklabels(["N: aperture\nin data", "P: size spread\nin data"])
fig.suptitle("Part C, all 18 fits (3 contrasts × 3 radii): when the radius goes wrong, the chemistry and scale parameters go wrong with it (vertical line = truth)",
             color=TXT, fontsize=10.5)
fig.tight_layout(); fig.savefig(f"{OUT}/4_parameter_leakage.png"); plt.close(fig)
print("ok")
