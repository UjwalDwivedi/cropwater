"""Quality checks on the cube. Region-aware, robust (median + smoothing), coverage-gated.
Real data is messy: a plain mean over all regions is hijacked by fog gaps and by region mix."""
import argparse, json, datetime as dt, warnings
warnings.filterwarnings("ignore", category=RuntimeWarning)
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from _common import load_config

ap = argparse.ArgumentParser()
ap.add_argument("--root", default=".")
ap.add_argument("--min-fields", type=int, default=30, help="fields needed in a region for a crop check")
a = ap.parse_args()
cfg = load_config(a.root)
proc = Path(a.root) / cfg["paths"]["processed"]; rep = Path(a.root) / cfg["paths"]["reports"]
(rep / "figures").mkdir(parents=True, exist_ok=True)
z = np.load(proc / "field_cube.npz"); X, M, W = z["X"], z["M"], z["W"]
man = json.load(open(proc / "cube_manifest.json")); meta = pd.read_parquet(proc / "field_meta.parquet")
ch, names = man["channels"], man["classes"]; T = X.shape[1]
starts = [dt.date.fromisoformat(w[0]) for w in man["windows"]]
mid = [s + dt.timedelta(days=cfg["season"]["window_days"] // 2) for s in starts]
cls, reg = meta.class_idx.to_numpy(), meta.region_id.to_numpy()
lab = ((meta.split == "train") & (meta.class_idx >= 0)).to_numpy()
ndvi, vv, vh = X[:, :, ch.index("NDVI")], X[:, :, ch.index("VV_db")], X[:, :, ch.index("VH_db")]
mn = a.min_fields


def n_in(c, r): return int((lab & (cls == names.index(c)) & (reg == r)).sum()) if c in names else 0
def best_region(*cs):
    cands = [(min(n_in(c, r) for c in cs), r) for r in np.unique(reg) if r >= 0]
    n, r = max(cands) if cands else (0, -1)
    return (r, n)


def curve(arr, c, r, min_cov=0.4):
    """Median over fields in one region, windows with < min_cov coverage blanked, 3-window running median."""
    sel = lab & (cls == names.index(c)) & (reg == r)
    sub = arr[sel]
    with np.errstate(all="ignore"):
        m = np.nanmedian(sub, axis=0); m[np.isfinite(sub).mean(0) < min_cov] = np.nan
        sm = np.array([np.nanmedian(m[max(0, i - 1):i + 2]) if np.isfinite(m[max(0, i - 1):i + 2]).any() else np.nan for i in range(T)])
    return sm


def peak(sm): return (mid[int(np.nanargmax(sm))], float(np.nanmax(sm))) if np.isfinite(sm).any() else (None, np.nan)


checks = []
def chk(name, ok, detail): checks.append(("PASS" if ok else "WARN", name, detail))
def skip(name, why): checks.append(("SKIP", name, why))

# crop calendar checks (each inside ONE region, so region mix cannot distort them)
r_w, n_w = best_region("Wheat")
if n_w >= mn:
    pw = peak(curve(ndvi, "Wheat", r_w))
    chk(f"Wheat NDVI peaks 5 Feb - 25 Mar (region {r_w}, n={n_w})",
        pw[0] and dt.date(pw[0].year, 2, 5) <= pw[0] <= dt.date(pw[0].year, 3, 25), f"{pw[0]}, NDVI {pw[1]:.2f}")
else: skip("Wheat peak timing", f"fewer than {mn} wheat fields in any region")
r_wm, n_wm = best_region("Wheat", "Mustard")
if n_wm >= mn:
    pw, pm = peak(curve(ndvi, "Wheat", r_wm)), peak(curve(ndvi, "Mustard", r_wm))
    chk(f"Mustard peaks before wheat (region {r_wm}, n>={n_wm})", pm[0] and pw[0] and pm[0] < pw[0], f"mustard {pm[0]} vs wheat {pw[0]}")
else: skip("Mustard before wheat", "no region has enough of both")
r_wf, n_wf = best_region("Wheat", "Fallow")
if n_wf >= mn:
    pw, pf = peak(curve(ndvi, "Wheat", r_wf)), peak(curve(ndvi, "Fallow", r_wf))
    chk(f"Fallow peak NDVI >= 0.2 below wheat (region {r_wf}, n>={n_wf})", pf[1] <= pw[1] - 0.2, f"fallow {pf[1]:.2f} vs wheat {pw[1]:.2f}")
else: skip("Fallow vs wheat", "no region has enough of both")
r_sf, n_sf = best_region("Sugarcane", "Fallow")
if n_sf >= mn:
    cs, cf = curve(ndvi, "Sugarcane", r_sf)[:8], curve(ndvi, "Fallow", r_sf)[:8]
    chk(f"Sugarcane greener than fallow in Oct-Dec (region {r_sf}, n>={n_sf})", np.nanmedian(cs) > np.nanmedian(cf), f"{np.nanmedian(cs):.2f} vs {np.nanmedian(cf):.2f}")
else: skip("Sugarcane vs fallow", f"no region has {mn}+ of both (sugarcane is rare)")

# data cleanliness
obs = ndvi[np.isfinite(ndvi)]
chk("NDVI < 0 in under 1% of observations", (obs < 0).mean() < 0.01, f"{(obs < 0).mean():.2%}")
chk("|NDVI| >= 0.99 in under 0.1% of observations (division artefacts)", (np.abs(obs) >= 0.99).mean() < 0.001, f"{(np.abs(obs) >= 0.99).mean():.3%}")
chk("Sentinel-2 observed in >= 70% of field-windows", M[:, :, 0].mean() >= 0.7, f"{M[:, :, 0].mean():.1%}, worst window {M[:, :, 0].mean(0).min():.0%}")
chk("Sentinel-1 observed in >= 90% of field-windows", M[:, :, 1].mean() >= 0.9, f"{M[:, :, 1].mean():.1%}")
chk("No field entirely unobserved by Sentinel-2", (M[:, :, 0].sum(1) > 0).all(), f"{int((M[:, :, 0].sum(1) == 0).sum())} fields")
et = W[:, :, man["wx_channels"].index("et0_mm")] / cfg["season"]["window_days"]
chk("Mean daily ET0 between 1.5 and 5 mm/day", 1.5 <= np.nanmean(et) <= 5, f"{np.nanmean(et):.2f}")

# figures: reference region = the one with most wheat
fig, axs = plt.subplots(1, 3, figsize=(17, 4))
for ax, arr, title in zip(axs, [ndvi, vv, vh], ["NDVI", "VV (dB)", "VH (dB)"]):
    for c in names:
        if c != "Other" and n_in(c, r_w) >= mn:
            ax.plot(mid, curve(arr, c, r_w, 0.0 if title != "NDVI" else 0.4), label=f"{c} ({n_in(c, r_w)})")
    ax.set_title(f"{title}: median per class, region {r_w} only"); ax.tick_params(axis="x", rotation=45)
axs[0].legend(fontsize=8); fig.tight_layout(); fig.savefig(rep / "figures/class_curves.png", dpi=130); plt.close(fig)
fig, ax = plt.subplots(figsize=(8, 3.5))
ax.plot(mid, M[:, :, 0].mean(0), label="Sentinel-2 observed"); ax.plot(mid, M[:, :, 1].mean(0), label="Sentinel-1 observed")
ax.set_ylim(0, 1.02); ax.legend(); ax.set_title("Share of fields observed per window"); ax.tick_params(axis="x", rotation=45)
fig.tight_layout(); fig.savefig(rep / "figures/coverage.png", dpi=130); plt.close(fig)

s2n = M[:, :, 0].sum(1)
txt = f"""# Phase 1 QA ({man['season']})

Cube: {X.shape[0]} fields x {T} windows x {X.shape[2]} channels (+{W.shape[2]} weather channels)
S2 observed windows per field: median {int(np.median(s2n))} of {T}; fields with < 10 observed: {int((s2n < 10).sum())}

## Checks (WARN = look at the figures and run 15_diagnose_cube.py before trusting the data)
""" + "\n".join(f"- {s}: {n} ({d})" for s, n, d in checks) + "\n\nFigures: figures/class_curves.png, figures/coverage.png\n"
(rep / "phase1_qa.md").write_text(txt); print(txt)