"""Load the cleaned cube + splits, normalise with TRAIN statistics only."""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np, pandas as pd
from .config import load_config


def load_dataset(root=".", clean=True):
    cfg = load_config(root); proc = Path(root) / cfg["paths"]["processed"]
    z = np.load(proc / ("field_cube_clean.npz" if clean and (proc / "field_cube_clean.npz").exists() else "field_cube.npz"))
    meta = pd.read_parquet(proc / "field_meta.parquet")
    sp = pd.read_parquet(Path(root) / "splits" / f"splits_{cfg['splits']['version']}.parquet")
    assert (sp.field_id.to_numpy() == meta.field_id.to_numpy()).all() and (z["field_id"] == sp.field_id.to_numpy()).all()
    man = json.load(open(proc / "cube_manifest.json"))
    return dict(X=z["X"], M=z["M"], W=z["W"], meta=meta, splits=sp, manifest=man, cfg=cfg)


def fit_normalizer(A: np.ndarray, rows: np.ndarray) -> dict:
    """Per-channel mean/std over observed (finite) values of the given rows."""
    sub = A[rows].reshape(-1, A.shape[-1])
    with np.errstate(all="ignore"):
        mu, sd = np.nanmean(sub, 0), np.nanstd(sub, 0)
    return {"mean": mu.tolist(), "std": np.where(sd > 1e-6, sd, 1.0).tolist()}


def normalize(A: np.ndarray, norm: dict) -> np.ndarray:
    """Standardise; missing values become 0 (the mean). The observation mask is kept separately."""
    out = (A - np.asarray(norm["mean"], np.float32)) / np.asarray(norm["std"], np.float32)
    return np.nan_to_num(out, nan=0.0).astype(np.float32)
