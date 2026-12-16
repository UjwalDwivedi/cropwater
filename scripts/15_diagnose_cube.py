"""Why does the cube look the way it does? Region-by-region coverage, contamination and a
'missingness shortcut' test. Output decides how we clean the cube (no guessing)."""
import argparse, json, datetime as dt, warnings
warnings.filterwarnings("ignore", category=RuntimeWarning)
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.metrics import accuracy_score
from _common import load_config

ap = argparse.ArgumentParser(); ap.add_argument("--root", default=".")
a = ap.parse_args()
cfg = load_config(a.root)
proc = Path(a.root) / cfg["paths"]["processed"]; rep = Path(a.root) / cfg["paths"]["reports"]
z = np.load(proc / "field_cube.npz"); X, M = z["X"], z["M"]
man = json.load(open(proc / "cube_manifest.json")); meta = pd.read_parquet(proc / "field_meta.parquet")
ch, names = man["channels"], man["classes"]; T = X.shape[1]
starts = [dt.date.fromisoformat(w[0]) for w in man["windows"]]
reg, cls = meta.region_id.to_numpy(), meta.class_idx.to_numpy()
lab = ((meta.split == "train") & (meta.class_idx >= 0)).to_numpy()
ndvi, b2 = X[:, :, ch.index("NDVI")], X[:, :, ch.index("B2")]
out = []

# 1. region table + coverage heatmap
regs = [r for r in np.unique(reg) if (reg == r).sum() >= 50]
tab = pd.DataFrame({"fields": [(reg == r).sum() for r in regs],
                    "lon": [meta.lon[reg == r].mean().round(2) for r in regs], "lat": [meta.lat[reg == r].mean().round(2) for r in regs],
                    "S2_observed": [M[reg == r, :, 0].mean().round(3) for r in regs],
                    "worst_window": [M[reg == r, :, 0].mean(0).min().round(2) for r in regs]}, index=pd.Index(regs, name="region"))
out.append("## 1. Regions and Sentinel-2 coverage\n" + tab.to_string())
cov = np.array([M[reg == r, :, 0].mean(0) for r in regs])
fig, ax = plt.subplots(figsize=(10, 2.2 + 0.5 * len(regs)))
im = ax.imshow(cov, aspect="auto", vmin=0, vmax=1, cmap="viridis")
ax.set_yticks(range(len(regs))); ax.set_yticklabels([f"region {r}" for r in regs])
ax.set_xticks(range(0, T, 3)); ax.set_xticklabels([starts[i].strftime("%d %b") for i in range(0, T, 3)], rotation=45)
fig.colorbar(im, label="share of fields observed"); ax.set_title("Sentinel-2 coverage by region and window")
fig.tight_layout(); fig.savefig(rep / "figures/coverage_by_region.png", dpi=130); plt.close(fig)

# 2. class curves per region (median, coverage-gated)
big = [r for r in regs if (lab & (reg == r)).sum() >= 200]
fig, axs = plt.subplots(1, max(len(big), 1), figsize=(5.5 * max(len(big), 1), 3.8), sharey=True)
for ax, r in zip(np.atleast_1d(axs), big):
    for i, c in enumerate(names):
        sel = lab & (reg == r) & (cls == i)
        if c != "Other" and sel.sum() >= 30:
            sub = ndvi[sel]
            with np.errstate(all="ignore"): m = np.nanmedian(sub, 0); m[np.isfinite(sub).mean(0) < 0.4] = np.nan
            ax.plot(range(T), m, label=f"{c} ({sel.sum()})")
    ax.set_title(f"NDVI median, region {r}"); ax.set_xlabel("8-day window"); ax.legend(fontsize=7)
fig.tight_layout(); fig.savefig(rep / "figures/curves_by_region.png", dpi=130); plt.close(fig)

# 3. contamination: extreme values, haze signature, spikes
o = ndvi[np.isfinite(ndvi)]
q = np.quantile(o, [0.001, 0.01, 0.5, 0.99, 0.999])
out.append(f"\n## 2. NDVI value distribution\nquantiles 0.1/1/50/99/99.9%: {np.round(q, 3).tolist()}\n"
           f"share < 0: {(o < 0).mean():.2%}   share >= 0.95: {(o >= 0.95).mean():.2%}   share |NDVI|>=0.99: {(np.abs(o) >= 0.99).mean():.3%}")
covw = M[:, :, 0].mean(0)
low = np.isin(np.arange(T), np.where(covw < 0.6)[0])
def med(a_): a_ = a_[np.isfinite(a_)]; return float(np.median(a_)) if a_.size else float("nan")
out.append(f"\n## 3. Haze signature (blue reflectance B2; haze raises it)\nlow-coverage windows ({int(low.sum())}): median B2 {med(b2[:, low]):.4f}   "
           f"high-coverage windows ({int((~low).sum())}): median B2 {med(b2[:, ~low]):.4f}")
pad = np.pad(ndvi, ((0, 0), (2, 2)), constant_values=np.nan)
nb = np.stack([pad[:, k:k + T] for k in (0, 1, 3, 4)], 0)       # neighbours at -2,-1,+1,+2
with np.errstate(all="ignore"):
    nmed = np.nanmedian(nb, 0); enough = np.isfinite(nb).sum(0) >= 2
spike = np.isfinite(ndvi) & enough & (np.abs(ndvi - nmed) > 0.25)
out.append(f"\n## 4. Spikes (|NDVI - median of neighbours| > 0.25)\nshare of observations flagged: {spike.sum() / np.isfinite(ndvi).sum():.2%}   "
           f"in low-coverage windows: {spike[:, low].sum() / max(np.isfinite(ndvi[:, low]).sum(), 1):.2%}   "
           f"in high-coverage windows: {spike[:, ~low].sum() / max(np.isfinite(ndvi[:, ~low]).sum(), 1):.2%}")

# 4. can the model cheat from WHICH windows are missing?
sel = lab; y = cls[sel]; F = M[sel][:, :, 0].astype(float)
pred = cross_val_predict(LogisticRegression(max_iter=2000), F, y, cv=StratifiedKFold(5, shuffle=True, random_state=0))
yr = reg[sel]; predr = cross_val_predict(LogisticRegression(max_iter=2000), F, yr, cv=StratifiedKFold(5, shuffle=True, random_state=0))
maj = np.bincount(y).max() / len(y)
out.append(f"\n## 5. Missingness shortcut test (mask pattern only, no satellite values)\n"
           f"predicts CROP: accuracy {accuracy_score(y, pred):.3f} vs always-majority {maj:.3f}\n"
           f"predicts REGION: accuracy {accuracy_score(yr, predr):.3f} vs always-majority {np.bincount(yr[yr >= 0]).max() / len(yr):.3f}")
txt = "# Phase 1 diagnostics\n\n" + "\n".join(out) + "\n\nFigures: figures/coverage_by_region.png, figures/curves_by_region.png\n"
(rep / "phase1_diagnostics.md").write_text(txt); print(txt)