"""Command-area layer: official file if you have one, OSM canal-distance zones otherwise."""
from __future__ import annotations
import time

import geopandas as gpd
import requests
from shapely.geometry import LineString
from shapely.ops import unary_union

from .geo import INDIA_ALBERS

MIRRORS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
]
HEADERS = {"User-Agent": "cropwater-research/0.1 (personal ML project)"}


def fetch_osm_canals(bbox_4326, retries=2, pause=3.0):
    """Query Overpass. Raises if every mirror fails, so 'server busy' is never mistaken for 'no canals'."""
    w, s, e, n = bbox_4326
    q = f'[out:json][timeout:90];way["waterway"="canal"]({s},{w},{n},{e});out geom;'
    last = None
    for url in MIRRORS:
        for _ in range(retries):
            try:
                r = requests.post(url, data={"data": q}, headers=HEADERS, timeout=120)
                if r.status_code == 200:
                    js = r.json()
                    if js.get("remark") and not js.get("elements"):
                        last = f"{url}: {js['remark']}"   # server-side timeout/overload
                    else:
                        return js                          # genuine answer (may be truly empty)
                else:
                    last = f"{url}: HTTP {r.status_code}"
            except Exception as ex:  # network / JSON errors
                last = f"{url}: {ex!r}"
            time.sleep(pause)
    raise RuntimeError(f"Overpass failed on all mirrors. Last error: {last}")


def canal_length_km(canals_4326: gpd.GeoDataFrame) -> float:
    c = canals_4326[canals_4326.waterway == "canal"]
    return float(c.to_crs(INDIA_ALBERS).length.sum() / 1000) if len(c) else 0.0


def canals_from_overpass(js: dict) -> gpd.GeoDataFrame:
    lines, kinds = [], []
    for el in js.get("elements", []):
        g = el.get("geometry")
        if el.get("type") == "way" and g and len(g) >= 2:
            lines.append(LineString([(p["lon"], p["lat"]) for p in g]))
            kinds.append(el.get("tags", {}).get("waterway", "canal"))
    return gpd.GeoDataFrame({"waterway": kinds}, geometry=lines, crs=4326)


def canal_distance_zones(canals_4326: gpd.GeoDataFrame, aoi_4326, buffers_km=(1, 3, 5)):
    """near / mid / far rings around canals, clipped to the AOI."""
    c = canals_4326[canals_4326.waterway == "canal"].to_crs(INDIA_ALBERS)
    if c.empty:
        raise ValueError("No canal ways found in AOI; supply an official boundary with --from-file")
    line = unary_union(c.geometry)
    aoi = gpd.GeoSeries([aoi_4326], crs=4326).to_crs(INDIA_ALBERS).iloc[0]
    b = [line.buffer(k * 1000) for k in buffers_km]
    names = ["near", "mid", "far"]
    geoms, zones, prev = [], [], None
    for nm, g in zip(names, b):
        ring = g if prev is None else g.difference(prev)
        geoms.append(ring.intersection(aoi))
        zones.append(f"{nm} ({'0' if prev is None else buffers_km[names.index(nm)-1]}-{buffers_km[names.index(nm)]} km)")
        prev = g
    geoms.append(aoi.difference(prev))
    zones.append(f"outside (>{buffers_km[-1]} km)")
    return gpd.GeoDataFrame({"zone": zones}, geometry=geoms, crs=INDIA_ALBERS).to_crs(4326)