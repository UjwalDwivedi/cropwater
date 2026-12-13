"""Step 4: command-area layer. Official file if given, else OSM canal-distance zones.

  python scripts/04_command_area.py --scan          # which AOI candidates have canals in OSM?
  python scripts/04_command_area.py                 # build zones for the current AOI
  python scripts/04_command_area.py --from-file X   # use an official boundary instead
"""
import argparse, sys, time
from pathlib import Path
import geopandas as gpd
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cropwater.config import load_config
from cropwater.command import (fetch_osm_canals, canals_from_overpass, canal_distance_zones, canal_length_km)

ap = argparse.ArgumentParser()
ap.add_argument("--root", default=".")
ap.add_argument("--from-file", default=None, help="official command-area boundary (shp/geojson/gpkg)")
ap.add_argument("--scan", action="store_true", help="check every AOI candidate for OSM canals")
a = ap.parse_args()
root = Path(a.root); cfg = load_config(root)
interim = root / cfg["paths"]["interim"]; rep = root / cfg["paths"]["reports"]
PAD = 0.05  # degrees, about 5 km

if a.scan:
    cands = gpd.read_file(rep / "aoi_candidates.geojson")
    print(f"{'rank':>4} {'fields':>7} {'canal ways':>11} {'canal km':>9}   AOI bounds (lon_min, lat_min, lon_max, lat_max)")
    best = None
    for _, r in cands.iterrows():
        b = r.geometry.buffer(PAD).bounds
        canals = canals_from_overpass(fetch_osm_canals(b))
        km = canal_length_km(canals)
        print(f"{int(r['rank']):>4} {int(r['n_fields']):>7} {len(canals):>11} {km:>9.1f}   "
              f"{tuple(round(v, 3) for v in r.geometry.bounds)}")
        if best is None or km > best[1]:
            best = (int(r["rank"]), km)
        time.sleep(2)  # be polite to the free server
    if best and best[1] > 0:
        print(f"\nMost canals: rank {best[0]} ({best[1]:.1f} km). Run:\n"
              f"  python scripts/03_select_aoi.py --pick {best[0]}\n  python scripts/04_command_area.py")
    else:
        print("\nNo candidate has canals in OpenStreetMap. Use an official boundary:\n"
              "  python scripts/04_command_area.py --from-file <India-WRIS/Bhuvan file>\n"
              "or raise aoi.n_candidates in configs/project.yaml and re-run 03 then --scan.")
    sys.exit(0)

aoi = gpd.read_file(interim / "aoi.geojson").geometry.iloc[0]
print("AOI bounds:", tuple(round(v, 3) for v in aoi.bounds))

if a.from_file:
    g = gpd.read_file(a.from_file).to_crs(4326)
    out = gpd.clip(g, aoi.buffer(PAD))
    if out.empty:
        sys.exit("The official file does not overlap this AOI.")
    out["zone"] = "command_area"
    kind = "official"
else:
    canals = canals_from_overpass(fetch_osm_canals(aoi.buffer(PAD).bounds))
    print(f"OSM canal ways in AOI(+5km): {len(canals)}  ({canal_length_km(canals):.1f} km)")
    if len(canals) == 0:
        sys.exit("Server answered normally but there are no mapped canals here.\n"
                 "Run `python scripts/04_command_area.py --scan` to find a candidate AOI that has canals.")
    canals.to_file(interim / "canals_osm.geojson", driver="GeoJSON")
    out = canal_distance_zones(canals, aoi, cfg["command"]["canal_buffers_km"])
    kind = "osm_proxy"

out["source"] = kind
out.to_file(interim / "command_area.geojson", driver="GeoJSON")
print(f"wrote command_area.geojson ({kind}); zones: {out.zone.tolist()}")

f = gpd.read_parquet(interim / "fields_audited.parquet")
inside = f[f.within(aoi)]
j = gpd.sjoin(gpd.GeoDataFrame(inside[["field_id", "class_idx"]], geometry=inside.geometry.representative_point(), crs=4326),
              out[["zone", "geometry"]], predicate="within")
print("\nfields in AOI by zone:\n", j.zone.value_counts().to_string())