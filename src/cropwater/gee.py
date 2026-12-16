"""Earth Engine side of Phase 1. `ee` is imported lazily so the rest of the package works without it."""
from __future__ import annotations
import json
import time

import pandas as pd
import shapely

from .processing import S2_RAW

ERA5_BANDS = {  # ERA5-Land DAILY_AGGR band -> short name
    "temperature_2m": "t2m", "temperature_2m_min": "t2m_min", "temperature_2m_max": "t2m_max",
    "dewpoint_temperature_2m": "td2m", "surface_pressure": "p_sfc",
    "surface_net_solar_radiation_sum": "ssr", "surface_net_thermal_radiation_sum": "str",
    "volumetric_soil_water_layer_1": "sm1",
}


def init_ee(project: str):
    import ee
    try:
        ee.Initialize(project=project)
    except Exception:
        ee.Authenticate(); ee.Initialize(project=project)
    return ee


def with_retries(fn, tries=5, base=5.0):
    for k in range(tries):
        try:
            return fn()
        except Exception:
            if k == tries - 1:
                raise
            time.sleep(base * 2 ** k)


# ---------- images ----------
def s2_window(ee, start, end, max_cloudy):
    """Median of cloud-masked Sentinel-2 L2A reflectances + indices + valid-pixel band."""
    scl_bad = [0, 1, 3, 8, 9, 10, 11]  # nodata, saturated, shadow, clouds, cirrus, snow

    def prep(img):
        scl = img.select("SCL")
        ok = scl.neq(scl_bad[0])
        for c in scl_bad[1:]:
            ok = ok.And(scl.neq(c))
        # clipped/zero reflectance (dark or saturated pixels) makes NDVI/EVI blow up
        ok = ok.And(img.select("B2").gt(0)).And(img.select("B4").gt(0)).And(img.select("B8").gt(0))
        return img.select(S2_RAW).multiply(0.0001).toFloat().updateMask(ok)   # plain Float so it merges with the blank

    col = (ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED").filterDate(start, end)
           .filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", max_cloudy)).map(prep))
    # a fully masked blank guarantees the band names exist even when a window has no scenes
    blank = ee.Image.constant([0] * len(S2_RAW)).rename(S2_RAW).toFloat().updateMask(ee.Image.constant(0))
    b = col.merge(ee.ImageCollection([blank])).median()
    ndvi = b.normalizedDifference(["B8", "B4"]).rename("NDVI")
    evi = b.expression("2.5*(N-R)/(N+6*R-7.5*B+1)",
                       {"N": b.select("B8"), "R": b.select("B4"), "B": b.select("B2")}).clamp(-1, 1).rename("EVI")
    ndwi = b.normalizedDifference(["B8", "B11"]).rename("NDWI")  # Gao NDWI: canopy water content
    valid = b.select("B8").mask().rename("s2_valid")
    return b.addBands([ndvi, evi, ndwi, valid])


def s1_window(ee, start, end, pad_days):
    """Mean backscatter in LINEAR power over window +/- pad (convert to dB after averaging)."""
    s = ee.Date(start).advance(-pad_days, "day"); e = ee.Date(end).advance(pad_days, "day")
    col = (ee.ImageCollection("COPERNICUS/S1_GRD").filterDate(s, e)
           .filter(ee.Filter.eq("instrumentMode", "IW"))
           .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VV"))
           .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VH"))
           .select(["VV", "VH"]))

    def to_lin(i):
        i = i.updateMask(i.gt(-30))  # drop border/no-signal pixels
        return ee.Image(10).pow(i.divide(10)).toFloat().rename(["VV_lin", "VH_lin"])

    blank = ee.Image.constant([0, 0]).rename(["VV_lin", "VH_lin"]).toFloat().updateMask(ee.Image.constant(0))
    m = col.map(to_lin).merge(ee.ImageCollection([blank])).mean()
    return m.addBands(m.select("VV_lin").mask().rename("s1_valid"))


def window_image(ee, start, end, cfg, with_s1=True):
    img = s2_window(ee, start, end, cfg["gee"]["s2_max_cloudy_pct"])
    return img.addBands(s1_window(ee, start, end, cfg["gee"]["s1_pad_days"])) if with_s1 else img


# ---------- extraction ----------
def fields_fc(ee, gdf_batch):
    feats = []
    for fid, g in zip(gdf_batch.field_id, gdf_batch.geometry):
        g = g.simplify(1e-5, preserve_topology=True)
        feats.append(ee.Feature(ee.Geometry(json.loads(shapely.to_geojson(g)), None, False), {"field_id": int(fid)}))
    return ee.FeatureCollection(feats)


def extract_fields(ee, gdf_batch, img, scale=10) -> pd.DataFrame:
    fc = fields_fc(ee, gdf_batch)
    red = ee.Reducer.mean().combine(ee.Reducer.stdDev(), sharedInputs=True)
    out = img.reduceRegions(collection=fc, reducer=red, scale=scale, tileScale=4)
    out = out.select(["field_id", ".*_mean", "NDVI_stdDev"], None, False)
    rows = [f["properties"] for f in with_retries(lambda: out.getInfo())["features"]]
    df = pd.DataFrame(rows)
    if len(df) != len(gdf_batch):
        raise RuntimeError(f"expected {len(gdf_batch)} features, got {len(df)}")
    df["field_id"] = df["field_id"].astype("int64")
    return df


def check_era5_bands(ee):
    have = set(ee.ImageCollection("ECMWF/ERA5_LAND/DAILY_AGGR").first().bandNames().getInfo())
    need = set(ERA5_BANDS) | {"u_component_of_wind_10m", "v_component_of_wind_10m", "total_precipitation_sum"}
    miss = sorted(need - have)
    if miss:
        raise RuntimeError(f"ERA5-Land bands not found: {miss}. Available: {sorted(have)}")


def weather_window_image(ee, start, end):
    era = ee.ImageCollection("ECMWF/ERA5_LAND/DAILY_AGGR").filterDate(start, end)

    def add_wind(i):
        sp = i.select("u_component_of_wind_10m").pow(2).add(i.select("v_component_of_wind_10m").pow(2)).sqrt()
        return i.addBands(sp.rename("wind10"))

    era = era.map(add_wind)
    mean_img = era.select(list(ERA5_BANDS) + ["wind10"]).mean().rename(list(ERA5_BANDS.values()) + ["wind10"])
    rain_era = era.select("total_precipitation_sum").sum().multiply(1000).rename("rain_era5_mm")
    chirps = ee.ImageCollection("UCSB-CHG/CHIRPS/DAILY").filterDate(start, end).select("precipitation").sum().rename("rain_chirps_mm")
    return mean_img.addBands([rain_era, chirps])


def extract_weather(ee, pts: pd.DataFrame, img, scale=5566) -> pd.DataFrame:
    feats = [ee.Feature(ee.Geometry.Point([float(r.lon), float(r.lat)]), {"wx_pid": r.wx_pid}) for r in pts.itertuples()]
    out = img.reduceRegions(collection=ee.FeatureCollection(feats), reducer=ee.Reducer.mean(), scale=scale)
    out = out.select([".*"], None, False)
    rows = [f["properties"] for f in with_retries(lambda: out.getInfo())["features"]]
    return pd.DataFrame(rows)