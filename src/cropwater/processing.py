"""Pure-python Phase 1 logic (no Earth Engine import): batching, ET0, cube assembly."""
from __future__ import annotations
import json
from pathlib import Path

import numpy as np
import pandas as pd

S2_RAW = ["B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B11", "B12"]
S2_IDX = ["NDVI", "EVI", "NDWI"]
S2_CH = S2_RAW + S2_IDX
CHANNELS = S2_CH + ["NDVI_std", "VV_db", "VH_db", "VH_minus_VV_db"]
WX_CHANNELS = ["tmean", "tmin", "tmax", "rain_chirps_mm", "rain_era5_mm", "et0_mm", "sm1"]
WX_BANDS = ["t2m", "t2m_min", "t2m_max", "td2m", "wind10", "p_sfc", "ssr", "str", "sm1",
            "rain_era5_mm", "rain_chirps_mm"]


# ---------- batching and bookkeeping ----------
def make_batches(meta: pd.DataFrame, batch_size: int) -> list[np.ndarray]:
    """Spatially coherent batches (same region, similar latitude) so each request touches few S2 tiles."""
    m = meta.assign(_lat_bin=np.floor(meta.lat / 0.1))
    order = m.sort_values(["region_id", "_lat_bin", "lon", "field_id"]).field_id.to_numpy()
    return [order[i:i + batch_size] for i in range(0, len(order), batch_size)]


def chunk_path(raw_dir: Path, wi: int, bi: int) -> Path:
    return Path(raw_dir) / f"w{wi:02d}_b{bi:03d}.parquet"


def check_manifest(raw_dir: Path, manifest: dict):
    """Refuse to resume a partial run made with different settings (would silently mix seasons)."""
    raw_dir = Path(raw_dir); raw_dir.mkdir(parents=True, exist_ok=True)
    p = raw_dir / "manifest.json"
    if p.exists():
        old = json.loads(p.read_text())
        if old != manifest:
            diff = {k: (old.get(k), manifest.get(k)) for k in set(old) | set(manifest) if old.get(k) != manifest.get(k)}
            raise RuntimeError(f"{raw_dir} was made with different settings {diff}. Delete that folder to start over.")
    else:
        p.write_text(json.dumps(manifest, indent=2, default=str))


def snap(v, grid):
    return np.round(np.asarray(v) / grid) * grid


def weather_points(meta: pd.DataFrame, grid: float) -> tuple[pd.DataFrame, pd.Series]:
    lon, lat = snap(meta.lon.values, grid), snap(meta.lat.values, grid)
    pid = pd.Series([f"{a:.3f}_{b:.3f}" for a, b in zip(lon, lat)], index=meta.field_id.values)
    pts = pd.DataFrame({"wx_pid": pid.values, "lon": lon, "lat": lat}).drop_duplicates("wx_pid").reset_index(drop=True)
    return pts, pid


# ---------- FAO-56 Penman-Monteith ----------
def sat_vp(t_c):
    return 0.6108 * np.exp(17.27 * t_c / (t_c + 237.3))


def et0_pm(tmean_c, es, ea, u2, rn, p_kpa, g=0.0):
    """Daily reference ET (mm/day). rn, g in MJ m-2 day-1; es, ea, p in kPa; u2 in m/s."""
    delta = 4098.0 * sat_vp(tmean_c) / (tmean_c + 237.3) ** 2
    gamma = 0.000665 * p_kpa
    num = 0.408 * delta * (rn - g) + gamma * 900.0 / (tmean_c + 273.0) * u2 * (es - ea)
    return np.maximum(num / (delta + gamma * (1.0 + 0.34 * u2)), 0.0)


def et0_from_era5(df: pd.DataFrame) -> np.ndarray:
    """Window-mean ERA5-Land inputs -> mean daily ET0 (mm/day). FAO-56 allows 10-day mean inputs."""
    tmean, tmin, tmax = df.t2m - 273.15, df.t2m_min - 273.15, df.t2m_max - 273.15
    td = df.td2m - 273.15
    es = (sat_vp(tmax) + sat_vp(tmin)) / 2.0
    ea = sat_vp(td)
    u2 = df.wind10 * 0.748             # 10 m -> 2 m (FAO-56 eq. 47)
    rn = (df.ssr + df.str) / 1e6       # J m-2 day-1 -> MJ m-2 day-1 (net thermal is negative)
    return et0_pm(tmean, es, ea, u2, rn, df.p_sfc / 1000.0)


# ---------- assemble the field x time x channel cube ----------
def _col(df, name):
    return df[name].to_numpy(float) if name in df else np.full(len(df), np.nan)


def assemble_cube(raw_dir, meta, windows, batches, min_valid_frac=0.5, allow_missing=False):
    raw_dir = Path(raw_dir)
    ids = meta.field_id.to_numpy()
    row = {fid: i for i, fid in enumerate(ids)}
    N, T, C = len(ids), len(windows), len(CHANNELS)
    X = np.full((N, T, C), np.nan, dtype=np.float32)
    V = np.zeros((N, T, 2), dtype=np.float32)    # raw valid pixel fractions (S2, S1)
    M = np.zeros((N, T, 2), dtype=bool)          # observed flags (S2, S1)
    missing = []
    for wi in range(T):
        for bi in range(len(batches)):
            p = chunk_path(raw_dir, wi, bi)
            if not p.exists():
                missing.append(p.name); continue
            d = pd.read_parquet(p)
            r = np.array([row[f] for f in d.field_id])
            s2v = np.nan_to_num(_col(d, "s2_valid_mean")); s1v = np.nan_to_num(_col(d, "s1_valid_mean"))
            ok2, ok1 = s2v >= min_valid_frac, s1v >= min_valid_frac
            for ci, name in enumerate(S2_CH):
                X[r, wi, ci] = np.where(ok2, _col(d, f"{name}_mean"), np.nan)
            X[r, wi, CHANNELS.index("NDVI_std")] = np.where(ok2, _col(d, "NDVI_stdDev"), np.nan)
            vv, vh = _col(d, "VV_lin_mean"), _col(d, "VH_lin_mean")
            with np.errstate(divide="ignore", invalid="ignore"):
                vv_db, vh_db = 10 * np.log10(vv), 10 * np.log10(vh)
            ok1 = ok1 & np.isfinite(vv_db) & np.isfinite(vh_db)
            X[r, wi, CHANNELS.index("VV_db")] = np.where(ok1, vv_db, np.nan)
            X[r, wi, CHANNELS.index("VH_db")] = np.where(ok1, vh_db, np.nan)
            X[r, wi, CHANNELS.index("VH_minus_VV_db")] = np.where(ok1, vh_db - vv_db, np.nan)
            V[r, wi, 0], V[r, wi, 1] = s2v, s1v
            M[r, wi, 0], M[r, wi, 1] = ok2, ok1
    if missing and not allow_missing:
        raise FileNotFoundError(f"{len(missing)} of {T*len(batches)} chunks missing, e.g. {missing[:3]}. Re-run the extraction.")
    return X, V, M, missing


def assemble_weather(raw_dir, pts, windows, window_days=8):
    """Per (point, window): mean temps, rain sums, ET0 sum (mm), soil moisture."""
    raw_dir = Path(raw_dir)
    frames = []
    for wi in range(len(windows)):
        p = raw_dir / f"w{wi:02d}.parquet"
        if not p.exists():
            raise FileNotFoundError(f"missing weather chunk {p.name}; re-run the weather extraction")
        d = pd.read_parquet(p); d["window"] = wi; frames.append(d)
    d = pd.concat(frames, ignore_index=True)
    out = pd.DataFrame({
        "wx_pid": d.wx_pid, "window": d.window,
        "tmean": d.t2m - 273.15, "tmin": d.t2m_min - 273.15, "tmax": d.t2m_max - 273.15,
        "rain_chirps_mm": d.rain_chirps_mm, "rain_era5_mm": d.rain_era5_mm,
        "et0_mm": et0_from_era5(d) * window_days, "sm1": d.sm1,
    })
    return out


def interp_nan(X: np.ndarray) -> np.ndarray:
    """Linear interpolation over time per row (only for quick probes, never for the main cube)."""
    out = X.copy(); t = np.arange(X.shape[1])
    for i in range(X.shape[0]):
        ok = np.isfinite(X[i])
        out[i] = np.interp(t, t[ok], X[i][ok]) if ok.any() else 0.0
    return out
