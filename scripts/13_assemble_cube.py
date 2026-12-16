"""Combine raw Earth Engine chunks into the model-ready cube: X[field, window, channel] + masks + weather."""
import argparse, json
from pathlib import Path
import numpy as np, pandas as pd
from _common import load_config, load_meta
from cropwater.config import season_windows
from cropwater.processing import (make_batches, assemble_cube, assemble_weather, CHANNELS, WX_CHANNELS)

ap = argparse.ArgumentParser()
ap.add_argument("--root", default=".")
a = ap.parse_args()
cfg = load_config(a.root); G = cfg["gee"]
meta, _ = load_meta(a.root, cfg)
wins = season_windows(cfg)
interim = Path(a.root) / cfg["paths"]["interim"]
out = Path(a.root) / cfg["paths"]["processed"]; out.mkdir(parents=True, exist_ok=True)
batches = make_batches(meta, G["batch_size"])

X, V, M, _ = assemble_cube(interim / "gee_raw", meta, wins, batches, G["min_valid_frac"])
wx = assemble_weather(interim / "weather_raw", None, wins, cfg["season"]["window_days"])
fw = pd.read_parquet(interim / "field_weather_point.parquet")
meta = meta.merge(fw, on="field_id", how="left")
assert meta.wx_pid.notna().all()
wx_idx = wx.set_index(["wx_pid", "window"])
W = np.full((len(meta), len(wins), len(WX_CHANNELS)), np.nan, dtype=np.float32)
for wi in range(len(wins)):
    sub = wx_idx.xs(wi, level="window").reindex(meta.wx_pid.values)
    W[:, wi, :] = sub[WX_CHANNELS].to_numpy(np.float32)

keep = ["field_id", "split", "crop_id", "class_idx", "region_id", "lon", "lat", "area_m2", "area_buf_m2", "wx_pid"]
meta[keep].to_parquet(out / "field_meta.parquet")
wx.to_parquet(out / "weather_windows.parquet")
np.savez_compressed(out / "field_cube.npz", X=X, V=V, M=M, W=W, field_id=meta.field_id.to_numpy())
json.dump({"season": cfg["season"]["name"], "windows": [[str(s), str(e)] for s, e in wins], "channels": CHANNELS,
           "wx_channels": WX_CHANNELS, "min_valid_frac": G["min_valid_frac"], "n_fields": int(len(meta)),
           "classes": json.load(open(interim / "class_map.json"))["classes"]},
          open(out / "cube_manifest.json", "w"), indent=2)
print(f"X {X.shape}  W {W.shape}  S2 observed {M[:,:,0].mean():.1%}  S1 observed {M[:,:,1].mean():.1%}")
print("wrote", out)
