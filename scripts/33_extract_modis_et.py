"""OPTIONAL: MODIS MOD16A2GF actual evapotranspiration per field and 8-day window (independent check for Phase 7).
Samples the 500 m pixel under each field centroid (fields are ~0.2 ha, so this is a coarse, mixed-pixel reference).
Resumable: one parquet per window in data/interim/modis_raw. Needs Earth Engine access like scripts 11/12.
NOT exercised against live Earth Engine by the test-suite; run with --dry-run first."""
import argparse, datetime as dt
from pathlib import Path
import numpy as np, pandas as pd
from tqdm import tqdm
from _common import load_config, load_meta
from cropwater.config import season_windows
from cropwater.gee import init_ee, with_retries
from cropwater.modis import best_composite, to_eight_day_mm

ap = argparse.ArgumentParser(); ap.add_argument("--root", default="."); ap.add_argument("--project", default=None)
ap.add_argument("--dry-run", action="store_true", help="2 windows, 20 pixels")
ap.add_argument("--batch", type=int, default=800)
a = ap.parse_args()
cfg = load_config(a.root); G = cfg["gee"]; snap = cfg["irrigation"]["modis_snap_deg"]
meta, _ = load_meta(a.root, cfg); wins = season_windows(cfg)
lon = np.round(meta.lon.to_numpy() / snap) * snap; lat = np.round(meta.lat.to_numpy() / snap) * snap
pid = pd.Series([f"{x:.4f}_{y:.4f}" for x, y in zip(lon, lat)], index=meta.field_id.to_numpy())
pts = pd.DataFrame({"pid": pid.values, "lon": lon, "lat": lat}).drop_duplicates("pid").reset_index(drop=True)
interim = Path(a.root) / cfg["paths"]["interim"]; raw = interim / ("modis_raw_dryrun" if a.dry_run else "modis_raw"); raw.mkdir(parents=True, exist_ok=True)
sel = list(range(len(wins)))[:2] if a.dry_run else list(range(len(wins)))
if a.dry_run: pts = pts.iloc[:20]
print(f"{len(meta)} fields -> {len(pid.unique())} MODIS pixels; {len(sel)} windows")
ee = init_ee(a.project or G["project"])
coll = ee.ImageCollection("MODIS/061/MOD16A2GF")
for wi in tqdm(sel):
    f = raw / f"w{wi:02d}.parquet"
    if f.exists(): continue
    cs, cdays, ov = best_composite(*wins[wi])
    img = coll.filterDate(cs.isoformat(), (cs + dt.timedelta(days=1)).isoformat()).first().select("ET")
    rows = []
    for i in range(0, len(pts), a.batch):
        chunk = pts.iloc[i:i + a.batch]
        feats = [ee.Feature(ee.Geometry.Point([float(r.lon), float(r.lat)]), {"pid": r.pid}) for r in chunk.itertuples()]
        out = img.reduceRegions(collection=ee.FeatureCollection(feats), reducer=ee.Reducer.first(), scale=500)
        got = with_retries(lambda: out.getInfo())["features"]
        rows += [{"pid": g["properties"]["pid"], "raw": g["properties"].get("first", g["properties"].get("ET"))} for g in got]
    d = pd.DataFrame(rows); d["et_mm"] = to_eight_day_mm(d.raw.astype(float).to_numpy(), cdays)
    d["window"] = wi; d["composite_start"] = cs.isoformat(); d["overlap_days"] = ov; d.to_parquet(f)
if a.dry_run:
    d = pd.read_parquet(raw / "w00.parquet"); print(d.describe().to_string()); raise SystemExit("dry run done (nothing assembled)")
T = len(wins); et = np.full((len(meta), T), np.nan, np.float32); idx = {p: i for i, p in enumerate(pid.values)}
fid_pid = pid.values
for wi in range(T):
    d = pd.read_parquet(raw / f"w{wi:02d}.parquet").set_index("pid").et_mm
    et[:, wi] = d.reindex(fid_pid).to_numpy(np.float32)
proc = Path(a.root) / cfg["paths"]["processed"]
np.savez_compressed(proc / "modis_et.npz", et=et, field_id=meta.field_id.to_numpy())
print(f"wrote {proc / 'modis_et.npz'}  coverage {np.isfinite(et).mean():.1%}")
