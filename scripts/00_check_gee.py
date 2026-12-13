"""Verify Earth Engine access and that every dataset ID we plan to use resolves."""
import argparse, json, sys
from pathlib import Path
import ee

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cropwater.config import load_config

DATASETS = {
    "Sentinel-2 L2A (harmonized)": "COPERNICUS/S2_SR_HARMONIZED",
    "S2 cloud probability": "COPERNICUS/S2_CLOUD_PROBABILITY",
    "Sentinel-1 GRD": "COPERNICUS/S1_GRD",
    "ERA5-Land daily": "ECMWF/ERA5_LAND/DAILY_AGGR",
    "CHIRPS daily rain": "UCSB-CHG/CHIRPS/DAILY",
    "MODIS ET 8-day": "MODIS/061/MOD16A2GF",
}

ap = argparse.ArgumentParser()
ap.add_argument("--root", default=".")
ap.add_argument("--project", required=True, help="your Google Cloud project registered for Earth Engine")
a = ap.parse_args()
cfg = load_config(a.root)

try:
    ee.Initialize(project=a.project)
except Exception:
    ee.Authenticate()
    ee.Initialize(project=a.project)

aoi_path = Path(a.root) / cfg["paths"]["interim"] / "aoi.geojson"
gj = json.loads(aoi_path.read_text())
geom = ee.Geometry(gj["features"][0]["geometry"])
s, e = str(cfg["season"]["start"]), str(cfg["season"]["end"])
print(f"AOI from {aoi_path}; season {s} -> {e}\n")
bad = 0
for name, ds in DATASETS.items():
    try:
        n = ee.ImageCollection(ds).filterDate(s, e).filterBounds(geom).size().getInfo()
        print(f"{'OK ' if n else 'EMPTY'} {name:30s} {ds:36s} images in AOI/season: {n}")
        bad += n == 0
    except Exception as ex:
        bad += 1
        print(f"FAIL {name:30s} {ds:36s} {str(ex)[:90]}")
sys.exit(1 if bad else 0)
