"""Label audit: class table, class merging rule, spatial region clusters."""
from __future__ import annotations
import numpy as np
import pandas as pd
from sklearn.cluster import DBSCAN

from .geo import lonlat_to_albers


def raw_class_table(fields: pd.DataFrame, crop_names: dict) -> pd.DataFrame:
    lab = fields[(fields.split == "train") & (fields.crop_id > 0)]
    g = lab.groupby("crop_id")
    t = pd.DataFrame({
        "fields_all": g.size(),
        "fields_usable": g.usable.sum(),
        "area_ha_usable": g.apply(lambda d: d.loc[d.usable, "area_buf_m2"].sum() / 1e4),
        "median_field_m2": g.area_m2.median(),
    })
    t["name"] = [crop_names.get(int(i), f"id{i}") for i in t.index]
    return t.sort_values("fields_usable", ascending=False)


def build_class_map(fields, crop_names, merge_groups, min_fields, fallow_id=4):
    """Merge similar crops, demote tiny classes to 'Other'. Returns dict."""
    id_to_final = {}
    for cid, name in crop_names.items():
        id_to_final[int(cid)] = name
    for gname, ids in merge_groups.items():
        for i in ids:
            id_to_final[int(i)] = gname
    lab = fields[(fields.split == "train") & (fields.crop_id > 0) & fields.usable].copy()
    lab["final"] = lab.crop_id.map(lambda c: id_to_final.get(int(c), f"id{c}"))
    counts = lab.final.value_counts()
    keep = [n for n, c in counts.items() if c >= min_fields]
    demoted = [n for n in counts.index if n not in keep]
    classes = keep + (["Other"] if demoted else [])
    name_to_idx = {n: i for i, n in enumerate(classes)}
    crop_to_class = {}
    for cid in sorted(set(lab.crop_id.astype(int))):
        n = id_to_final.get(cid, f"id{cid}")
        crop_to_class[cid] = name_to_idx[n if n in keep else "Other"]
    final_counts = lab.final.map(lambda n: n if n in keep else "Other").value_counts()
    return {
        "classes": classes,
        "crop_id_to_class": crop_to_class,
        "field_counts": {k: int(v) for k, v in final_counts.items()},
        "demoted": demoted,
        "min_fields_per_class": int(min_fields),
    }


def region_clusters(fields: pd.DataFrame, eps_km=30.0, min_samples=5) -> np.ndarray:
    x, y = lonlat_to_albers(fields.lon.values, fields.lat.values)
    return DBSCAN(eps=eps_km * 1000, min_samples=min_samples).fit_predict(np.c_[x, y])


def md_table(df: pd.DataFrame, floatfmt="{:,.1f}") -> str:
    """Markdown table; integer columns stay integers, NaN shows as a dash."""
    cols = [df.index.name or ""] + list(df.columns)
    out = ["| " + " | ".join(map(str, cols)) + " |", "|" + "---|" * len(cols)]
    for idx, *vals in df.itertuples(name=None):
        cells = [str(idx)] + [("-" if np.isnan(v) else floatfmt.format(v)) if isinstance(v, (float, np.floating)) else str(v) for v in vals]
        out.append("| " + " | ".join(cells) + " |")
    return "\n".join(out)
