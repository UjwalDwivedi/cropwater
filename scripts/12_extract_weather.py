"""Rainfall (CHIRPS, ERA5-Land) and ET0 inputs per 0.05-degree cell and 8-day window."""
import argparse
from pathlib import Path
import pandas as pd
from tqdm import tqdm
from _common import load_config, load_meta
from cropwater.config import season_windows
from cropwater.gee import init_ee, weather_window_image, extract_weather, check_era5_bands
from cropwater.processing import weather_points, check_manifest

ap = argparse.ArgumentParser()
ap.add_argument("--root", default="."); ap.add_argument("--project", default=None)
a = ap.parse_args()
cfg = load_config(a.root); G = cfg["gee"]
meta, _ = load_meta(a.root, cfg)
wins = season_windows(cfg)
pts, pid = weather_points(meta, G["weather_grid_deg"])
interim = Path(a.root) / cfg["paths"]["interim"]
raw = interim / "weather_raw"
check_manifest(raw, {"season": [str(wins[0][0]), str(wins[-1][1])], "grid": G["weather_grid_deg"], "n_points": int(len(pts))})
pts.to_parquet(interim / "weather_points.parquet")
pid.rename("wx_pid").rename_axis("field_id").reset_index().to_parquet(interim / "field_weather_point.parquet")
print(f"{len(meta)} fields share {len(pts)} weather cells")
ee = init_ee(a.project or G["project"]); check_era5_bands(ee)
for wi, (s, e) in enumerate(tqdm(wins)):
    p = raw / f"w{wi:02d}.parquet"
    if p.exists(): continue
    d = extract_weather(ee, pts, weather_window_image(ee, s.isoformat(), e.isoformat()))
    d.to_parquet(p)
print("done ->", raw)
