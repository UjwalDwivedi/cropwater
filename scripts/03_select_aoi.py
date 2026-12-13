"""Step 3: choose the pilot AOI by rule (density x class balance x optional canal overlap)."""
import argparse, json, sys
from pathlib import Path
import numpy as np, pandas as pd, geopandas as gpd
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cropwater.config import load_config
from cropwater.geo import lonlat_to_albers, INDIA_ALBERS
from cropwater.aoi import rank_windows

ap = argparse.ArgumentParser()
ap.add_argument("--root", default=".")
ap.add_argument("--pick", type=int, default=1, help="candidate rank to write as the AOI")
ap.add_argument("--command-file", default=None, help="optional official command-area polygon file")
a = ap.parse_args()
root = Path(a.root); cfg = load_config(root)
interim = root / cfg["paths"]["interim"]; rep = root / cfg["paths"]["reports"]
A = cfg["aoi"]

f = gpd.read_parquet(interim / "fields_audited.parquet")
lab = f[(f.split == "train") & f.usable & (f.class_idx >= 0)].copy()
cmap = json.loads((interim / "class_map.json").read_text())
x, y = lonlat_to_albers(lab.lon.values, lab.lat.values)

cmd = None
if a.command_file:
    cg = gpd.read_file(a.command_file).to_crs(INDIA_ALBERS)
    cmd = cg.geometry.unary_union

cand = rank_windows(x, y, lab.class_idx.values, len(cmap["classes"]), A["size_km"], A["stride_km"],
                    A["min_labelled_fields"], A["min_classes"], A["class_min"], cmd,
                    A["min_command_overlap"], A["n_candidates"])
if cand.empty:
    sys.exit("No window satisfies the AOI constraints. Lower aoi.min_labelled_fields / min_classes in the config.")

names = cmap["classes"]
cand = cand.rename(columns={f"class_{i}": n for i, n in enumerate(names)})
c4326 = cand.to_crs(4326)
b = c4326.geometry.bounds
cand["lon_min"], cand["lat_min"], cand["lon_max"], cand["lat_max"] = b.minx, b.miny, b.maxx, b.maxy
cand.drop(columns="geometry").to_csv(rep / "aoi_candidates.csv", index=False)
c4326.to_file(rep / "aoi_candidates.geojson", driver="GeoJSON")

pick = c4326.iloc[a.pick - 1:a.pick].copy()
pick["name"] = f"pilot_aoi_rank{a.pick}"
pick[["name", "rank", "n_fields", "score", "geometry"]].to_file(interim / "aoi.geojson", driver="GeoJSON")
print(cand.drop(columns="geometry").round(3).to_string(index=False))
print(f"\nwrote {interim/'aoi.geojson'} (candidate {a.pick}); inspect reports/aoi_candidates.geojson in QGIS or geojson.io")
