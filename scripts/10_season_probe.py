"""Which rabi season do the labels belong to? Extract NDVI for a field sample in 3 candidate
seasons and see which year the labels best match (crop rotation makes wrong years score lower)."""
import argparse, json
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from concurrent.futures import ThreadPoolExecutor
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.metrics import accuracy_score, f1_score
from _common import load_config, load_meta
from cropwater.config import season_windows
from cropwater.gee import init_ee, window_image, extract_fields
from cropwater.processing import interp_nan

ap = argparse.ArgumentParser()
ap.add_argument("--root", default="."); ap.add_argument("--project", default=None)
ap.add_argument("--per-class", type=int, default=70)
ap.add_argument("--shifts", default="-1,0,1", help="year shifts relative to the config season")
a = ap.parse_args()
cfg = load_config(a.root); root = a.root
meta, buf = load_meta(root, cfg)
cm = json.load(open(f"{root}/{cfg['paths']['interim']}/class_map.json"))
names = cm["classes"]
lab = meta[(meta.split == "train") & (meta.class_idx >= 0)].copy()
lab["cname"] = lab.class_idx.map(lambda i: names[i])
use = [c for c in ["Wheat", "Mustard", "Sugarcane", "Fallow", "Maize"] if c in names]
sample = pd.concat([g.sample(min(len(g), a.per_class), random_state=0) for c, g in lab.groupby("cname") if c in use])
geo = buf.set_index("field_id").loc[sample.field_id].reset_index()
print(f"probing {len(sample)} fields: {sample.cname.value_counts().to_dict()}")

ee = init_ee(a.project or cfg["gee"]["project"])
res, curves = {}, {}
for sh in [int(s) for s in a.shifts.split(",")]:
    wins = season_windows(cfg, sh)
    tag = f"{wins[0][0].year}-{str(wins[-1][1].year)[2:]}"
    def one(wi):
        s, e = wins[wi]
        img = window_image(ee, s.isoformat(), e.isoformat(), cfg, with_s1=False).select(["NDVI", "NDWI", "s2_valid"])
        d = extract_fields(ee, geo, img, cfg["gee"]["scale_m"]).set_index("field_id")
        ok = d.s2_valid_mean.fillna(0) >= cfg["gee"]["min_valid_frac"]
        return wi, d.NDVI_mean.where(ok), d.NDWI_mean.where(ok)
    with ThreadPoolExecutor(cfg["gee"]["workers"]) as ex:
        out = list(ex.map(one, range(len(wins))))
    nd = np.full((len(sample), len(wins)), np.nan); nw = nd.copy()
    for wi, v, w in out:
        nd[:, wi] = v.reindex(sample.field_id).to_numpy(); nw[:, wi] = w.reindex(sample.field_id).to_numpy()
    feats = np.hstack([interp_nan(nd), interp_nan(nw)])
    y = sample.cname.to_numpy()
    pred = cross_val_predict(RandomForestClassifier(300, random_state=0, n_jobs=-1), feats, y,
                             cv=StratifiedKFold(5, shuffle=True, random_state=0))
    res[tag] = dict(acc=accuracy_score(y, pred), f1=f1_score(y, pred, average="macro"), shift=sh,
                    missing=float(np.isnan(nd).mean()))
    curves[tag] = {c: np.nanmean(nd[y == c], axis=0) for c in use}
    print(f"{tag}: accuracy {res[tag]['acc']:.3f}  macro-F1 {res[tag]['f1']:.3f}  S2 missing {res[tag]['missing']:.0%}")

fig, axs = plt.subplots(1, len(curves), figsize=(5 * len(curves), 3.6), sharey=True)
for ax, (tag, cv) in zip(np.atleast_1d(axs), curves.items()):
    for c, v in cv.items(): ax.plot(v, label=c)
    ax.set_title(f"mean NDVI, season {tag}"); ax.set_xlabel("8-day window")
np.atleast_1d(axs)[0].legend(fontsize=8); fig.tight_layout()
fig.savefig(f"{root}/{cfg['paths']['reports']}/figures/season_probe.png", dpi=130)

ranked = sorted(res.items(), key=lambda kv: -kv[1]["f1"])
best, second = ranked[0], ranked[1] if len(ranked) > 1 else None
print("\nBest season:", best[0])
if second:
    margin = best[1]["f1"] - second[1]["f1"]
    print(f"Margin over {second[0]}: {margin:.3f} macro-F1 ->",
          "clear winner" if margin >= 0.05 else "NOT a clear winner (labels may be insensitive to year); keep the default and note it as an assumption")
print(f"Config currently uses shift 0 = {res and [k for k,v in res.items() if v['shift']==0][0]}. If another season wins, edit season.start/end/name in configs/project.yaml (shift both dates by that many years).")
