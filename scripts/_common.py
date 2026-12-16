import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import geopandas as gpd, pandas as pd
from cropwater.config import load_config


def load_meta(root, cfg):
    """Usable fields (labelled + unlabelled) with class info, one row per field_id."""
    interim = Path(root) / cfg["paths"]["interim"]
    f = gpd.read_parquet(interim / "fields_audited.parquet")
    f = f[f.usable].copy()
    if not f.field_id.is_unique:
        raise SystemExit("field_id is not unique across train/test; tell me before continuing")
    buf = gpd.read_parquet(interim / "fields_buffered.parquet")[["field_id", "geometry"]]
    return f.drop(columns="geometry").sort_values("field_id").reset_index(drop=True), buf
