"""Step 2: audit labels -> class table, class map, region clusters, figures, report."""
import argparse, json, sys
from pathlib import Path
import numpy as np, pandas as pd, geopandas as gpd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cropwater.config import load_config
from cropwater.audit import raw_class_table, build_class_map, region_clusters, md_table

ap = argparse.ArgumentParser()
ap.add_argument("--root", default=".")
a = ap.parse_args()
root = Path(a.root); cfg = load_config(root)
interim = root / cfg["paths"]["interim"]; rep = root / cfg["paths"]["reports"]
(rep / "figures").mkdir(parents=True, exist_ok=True)
L = cfg["labels"]

fields = gpd.read_parquet(interim / "fields.parquet")
names = {int(k): v for k, v in L["crop_names"].items()}

tbl = raw_class_table(fields, names); tbl.index.name = "crop_id"
cmap = build_class_map(fields, names, L["merge_groups"], L["min_fields_per_class"], L["fallow_id"])
(interim / "class_map.json").write_text(json.dumps(cmap, indent=2))

fields["region_id"] = region_clusters(fields, cfg["regions"]["dbscan_eps_km"], cfg["regions"]["dbscan_min_samples"])
fields["class_idx"] = fields.crop_id.map(cmap["crop_id_to_class"]).fillna(-1).astype(int)
fields.to_parquet(interim / "fields_audited.parquet")

lab = fields[(fields.split == "train") & (fields.crop_id > 0)]
reg = lab.groupby("region_id").agg(n_fields=("field_id", "size"), lon=("lon", "mean"), lat=("lat", "mean"))
reg["top_classes"] = [
    ", ".join(f"{cmap['classes'][c]}:{n}" for c, n in lab[lab.region_id == r].class_idx.value_counts().head(3).items() if c >= 0)
    for r in reg.index
]
reg.index.name = "region_id"

# figures
fig, ax = plt.subplots(figsize=(7, 4))
fc = pd.Series(cmap["field_counts"]).sort_values()
ax.barh(fc.index, fc.values); ax.axvline(cmap["min_fields_per_class"], color="r", ls="--", lw=1)
ax.set_xlabel("usable labelled fields"); ax.set_title("Final classes (red = min per class)")
fig.tight_layout(); fig.savefig(rep / "figures/class_counts.png", dpi=130); plt.close(fig)

fig, ax = plt.subplots(figsize=(6, 6))
sc = ax.scatter(fields.lon, fields.lat, c=fields.region_id, s=3, cmap="tab10")
for r, row in reg.iterrows():
    ax.annotate(f"region {r}", (row.lon, row.lat), fontsize=9, weight="bold")
ax.set_xlabel("lon"); ax.set_ylabel("lat"); ax.set_title("Field centroids by region cluster")
fig.tight_layout(); fig.savefig(rep / "figures/field_map.png", dpi=130); plt.close(fig)

fig, ax = plt.subplots(figsize=(6, 3.5))
ax.hist(np.log10(fields.area_m2.clip(lower=1)), bins=40)
ax.set_xlabel("log10 field area (m²)"); ax.set_title("Field size distribution")
fig.tight_layout(); fig.savefig(rep / "figures/field_area_hist.png", dpi=130); plt.close(fig)

n_tr = int((fields.split == "train").sum()); n_te = int((fields.split == "test").sum())
small = float((fields.area_buf_m2 < 400).mean())
report = f"""# Label audit

- Fields: {len(fields)} (train/labelled {n_tr}, test/unlabelled {n_te})
- Usable after {L['inner_buffer_m']} m inner buffer (>= {L['min_buffered_pixels']} px): {int(fields.usable.sum())}
- Fields too small after buffering: {small:.1%}
- Median field area: {fields.area_m2.median():,.0f} m²

## Raw crop table (labelled, usable)
{md_table(tbl)}

## Final classes (merge rule: groups {L['merge_groups']}, min {L['min_fields_per_class']} fields)
{md_table(pd.DataFrame({'fields': cmap['field_counts']}))}

Demoted to Other: {cmap['demoted'] or 'none'}

## Region clusters (name these states by looking at figures/field_map.png)
{md_table(reg)}

Figures: figures/class_counts.png, figures/field_map.png, figures/field_area_hist.png
"""
(rep / "label_audit.md").write_text(report)
print(report)
