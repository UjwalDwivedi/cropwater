"""Turn AgriFieldNet label rasters into clean field polygons."""
from __future__ import annotations
from pathlib import Path
 
import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.features import shapes
from shapely.geometry import shape
from shapely.ops import unary_union
from tqdm import tqdm
 
from .geo import utm_epsg
 
 
def find_chip_pairs(label_dir: str | Path):
    """Return [(field_ids.tif, label.tif | None)] for every chip.
 
    Handles both layouts seen in AgriFieldNet:
      flat:        <prefix>_<chip>_field_ids.tif  +  <prefix>_<chip>.tif   (the real download)
      per-folder:  <chip_dir>/field_ids.tif       +  <chip_dir>/raster_labels.tif
    """
    label_dir = Path(label_dir)
    pairs = []
    for fid in sorted(label_dir.rglob("*field_ids*.tif")):
        n = fid.name
        cands = [
            fid.with_name(n.replace("_field_ids", "")),            # flat layout
            fid.with_name(n.replace("field_ids", "raster_labels")),  # per-folder layout
        ]
        cands += sorted(fid.parent.glob("*raster_labels*.tif"))
        lab = next((c for c in cands if c.exists() and c != fid), None)
        pairs.append((fid, lab))
    return pairs
 
 
def polygonize_chip(fid_path, lab_path=None) -> gpd.GeoDataFrame:
    """One row per field in the chip, geometry in EPSG:4326."""
    with rasterio.open(fid_path) as src:
        fid = src.read(1)
        tr, crs = src.transform, src.crs
    lab = None
    if lab_path is not None:
        with rasterio.open(lab_path) as s:
            lab = s.read(1)
    valid = fid > 0
    cols = ["field_id", "crop_id", "n_pixels", "geometry"]
    if not valid.any():
        return gpd.GeoDataFrame(columns=cols, geometry="geometry", crs=4326)
 
    ids, counts = np.unique(fid[valid], return_counts=True)
    npx = dict(zip(ids.tolist(), counts.tolist()))
    crop = {}
    for i in ids.tolist():
        if lab is None:
            crop[i] = -1
        else:
            v = lab[fid == i]
            v = v[v > 0]
            crop[i] = int(np.bincount(v).argmax()) if v.size else -1
 
    parts: dict[int, list] = {}
    for geom, val in shapes(fid.astype("int32"), mask=valid, transform=tr):
        parts.setdefault(int(val), []).append(shape(geom))
    rows = [
        {"field_id": k, "crop_id": crop[k], "n_pixels": npx[k], "geometry": unary_union(g)}
        for k, g in parts.items()
    ]
    return gpd.GeoDataFrame(rows, geometry="geometry", crs=crs).to_crs(4326)
 
 
def build_split(label_dir, split: str) -> gpd.GeoDataFrame:
    pairs = find_chip_pairs(label_dir)
    if not pairs:
        raise FileNotFoundError(f"No *field_ids*.tif found under {label_dir}")
    n_lab = sum(l is not None for _, l in pairs)
    print(f"{split}: {len(pairs)} chips with field ids, {n_lab} with a label raster")
    if split == "train" and n_lab == 0:
        raise FileNotFoundError("No label rasters found next to the field_ids files; check file names")
    gdfs = [polygonize_chip(f, l) for f, l in tqdm(pairs, desc=f"polygonize {split}")]
    allg = pd.concat([g for g in gdfs if len(g)], ignore_index=True)
    allg = gpd.GeoDataFrame(allg, geometry="geometry", crs=4326)
 
    # A field cut by chip edges appears in several chips: merge pieces, vote on crop.
    votes = allg[allg.crop_id > 0].groupby(["field_id", "crop_id"]).n_pixels.sum().reset_index()
    best = votes.sort_values("n_pixels").drop_duplicates("field_id", keep="last")[["field_id", "crop_id"]]
    n_conflict = (votes.groupby("field_id").size() > 1).sum()
    if n_conflict:
        print(f"[warn] {split}: {n_conflict} fields have conflicting crop labels across chips (majority used)")
    dis = allg.dissolve(by="field_id", aggfunc={"n_pixels": "sum"}).reset_index()
    dis = dis.merge(best, on="field_id", how="left")
    dis["crop_id"] = dis["crop_id"].fillna(-1).astype(int)
    dis["split"] = split
    return dis
 
 
def add_geometry_stats(fields: gpd.GeoDataFrame, buffer_m=5.0, min_buffered_px=4):
    """Add area stats; return (fields, buffered_fields_for_usable_rows)."""
    fields = fields.reset_index(drop=True).copy()
    rp = fields.geometry.representative_point()
    fields["lon"], fields["lat"] = rp.x.values, rp.y.values
    fields["utm_epsg"] = [utm_epsg(x, y) for x, y in zip(fields.lon, fields.lat)]
    fields["area_m2"] = np.nan
    fields["area_buf_m2"] = np.nan
    buf_geoms = {}
    for epsg, idx in fields.groupby("utm_epsg").groups.items():
        sub = fields.loc[idx].to_crs(int(epsg))
        fields.loc[idx, "area_m2"] = sub.geometry.area.values
        b = sub.geometry.buffer(-buffer_m)
        fields.loc[idx, "area_buf_m2"] = b.area.values
        bg = gpd.GeoSeries(b.values, index=idx, crs=int(epsg)).to_crs(4326)
        buf_geoms.update(bg.to_dict())
    fields["usable"] = fields.area_buf_m2 >= min_buffered_px * 100
    use = fields[fields.usable]
    buf = gpd.GeoDataFrame(
        use.drop(columns="geometry"),
        geometry=[buf_geoms[i] for i in use.index],
        crs=4326,
    )
    return fields, buf
 