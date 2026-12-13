from __future__ import annotations
import geopandas as gpd
from pyproj import CRS

# Equal-area CRS for India: fine for counting/gridding/clustering at 10-1000 km.
INDIA_ALBERS = CRS.from_proj4(
    "+proj=aea +lat_1=12 +lat_2=28 +lat_0=20 +lon_0=80 +datum=WGS84 +units=m +no_defs"
)


def utm_epsg(lon: float, lat: float) -> int:
    zone = int((lon + 180) // 6) + 1
    return (32600 if lat >= 0 else 32700) + zone


def lonlat_to_albers(lon, lat):
    s = gpd.GeoSeries(gpd.points_from_xy(lon, lat), crs=4326).to_crs(INDIA_ALBERS)
    return s.x.values, s.y.values
