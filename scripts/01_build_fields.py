"""Step 1: label rasters -> clean field polygons (+ 5 m inner-buffered copy)."""
import argparse, sys
from pathlib import Path
import pandas as pd, geopandas as gpd
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cropwater.config import load_config
from cropwater.labels import build_split, add_geometry_stats

ap = argparse.ArgumentParser()
ap.add_argument("--root", default=".")
a = ap.parse_args()
cfg = load_config(a.root)
raw = Path(a.root) / cfg["paths"]["raw_labels"]
out = Path(a.root) / cfg["paths"]["interim"]
out.mkdir(parents=True, exist_ok=True)
L = cfg["labels"]

train = build_split(raw / L["train_subdir"], "train")
test = build_split(raw / L["test_subdir"], "test")
overlap = set(train.field_id) & set(test.field_id)
if overlap:
    print(f"[warn] {len(overlap)} field_ids appear in both train and test; keeping both rows")
fields = gpd.GeoDataFrame(pd.concat([train, test], ignore_index=True), geometry="geometry", crs=4326)
fields, buf = add_geometry_stats(fields, L["inner_buffer_m"], L["min_buffered_pixels"])

fields.to_parquet(out / "fields.parquet")
buf.to_parquet(out / "fields_buffered.parquet")
print(f"fields: {len(fields)} (train {int((fields.split=='train').sum())}, test {int((fields.split=='test').sum())}); "
      f"usable after {L['inner_buffer_m']} m buffer: {int(fields.usable.sum())}")
print(f"wrote {out/'fields.parquet'} and fields_buffered.parquet")
