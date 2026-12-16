"""Writes fake 'Earth Engine' chunks in the exact schema extract_fields/extract_weather return."""
import json
from pathlib import Path
import numpy as np, pandas as pd
from cropwater.processing import S2_RAW, make_batches, chunk_path, weather_points

PEAK = {"Wheat": (16, .75), "Mustard": (12, .65), "Maize": (20, .6), "Pulses": (13, .5), "Other": (17, .5)}


def ndvi_curve(name, T=25):
    t = np.arange(T)
    if name == "Fallow": return np.full(T, .18)
    if name == "Sugarcane": return np.full(T, .6) + .05 * np.sin(t / 4)
    c, a = PEAK.get(name, (16, .5))
    return .2 + (a - .2) * np.exp(-((t - c) ** 2) / (2 * 3.5 ** 2))


def write_fake(root, cfg, meta, windows, seed=0, cloud_p=.12):
    rng = np.random.default_rng(seed)
    names = json.load(open(Path(root) / cfg["paths"]["interim"] / "class_map.json"))["classes"]
    raw = Path(root) / cfg["paths"]["interim"] / "gee_raw"; raw.mkdir(parents=True, exist_ok=True)
    batches = make_batches(meta, cfg["gee"]["batch_size"])
    cls = meta.set_index("field_id").class_idx
    for wi in range(len(windows)):
        for bi, ids in enumerate(batches):
            n = len(ids)
            base = np.array([ndvi_curve(names[c] if c >= 0 else "Other")[wi] for c in cls.loc[ids]])
            ndvi = base + rng.normal(0, .03, n)
            cloudy = rng.random(n) < cloud_p
            d = pd.DataFrame({"field_id": ids, "window": wi})
            for b in S2_RAW: d[f"{b}_mean"] = np.clip(ndvi * .3 + rng.normal(.1, .01, n), 0, 1)
            d["NDVI_mean"], d["EVI_mean"], d["NDWI_mean"] = ndvi, ndvi * .8, ndvi * .5 - .1
            d["NDVI_stdDev"] = .04
            d["s2_valid_mean"] = np.where(cloudy, 0.0, 1.0)
            for c in [x for x in d.columns if x.endswith("_mean") and x != "s2_valid_mean"]:
                d.loc[cloudy, c] = np.nan   # real GEE omits properties when no valid pixels
            d["VV_lin_mean"] = 10 ** (-12 / 10) * (1 + ndvi * .3); d["VH_lin_mean"] = 10 ** (-19 / 10) * (1 + ndvi * .5)
            d["s1_valid_mean"] = 1.0
            d.to_parquet(chunk_path(raw, wi, bi))
    pts, _ = weather_points(meta, cfg["gee"]["weather_grid_deg"])
    wraw = Path(root) / cfg["paths"]["interim"] / "weather_raw"; wraw.mkdir(parents=True, exist_ok=True)
    for wi in range(len(windows)):
        n = len(pts)
        w = pd.DataFrame({"wx_pid": pts.wx_pid, "t2m": 290 + rng.normal(0, 1, n), "t2m_min": 284., "t2m_max": 297.,
                          "td2m": 282., "wind10": 1.8, "p_sfc": 99500., "ssr": 13e6, "str": -4.5e6, "sm1": .25,
                          "rain_era5_mm": rng.gamma(1, 2, n), "rain_chirps_mm": rng.gamma(1, 2, n)})
        w.to_parquet(wraw / f"w{wi:02d}.parquet")
    pts.to_parquet(Path(root) / cfg["paths"]["interim"] / "weather_points.parquet")
    _, pid = weather_points(meta, cfg["gee"]["weather_grid_deg"])
    pid.rename("wx_pid").rename_axis("field_id").reset_index().to_parquet(Path(root) / cfg["paths"]["interim"] / "field_weather_point.parquet")
    return batches
