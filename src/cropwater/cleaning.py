"""Cube cleaning that needs no guessing about individual fields: fog/cloud hits a whole scene,
so contamination is detected on the MEDIAN of many fields in a ~50 km cell and window."""
from __future__ import annotations
import warnings
import numpy as np
import pandas as pd
from .processing import S2_CH

FLAG_LOW, FLAG_DIP, FLAG_EXTREME = 1, 2, 4


def cell_ids(meta: pd.DataFrame, cell_deg: float) -> np.ndarray:
    return (np.floor(meta.lat.to_numpy() / cell_deg).astype(int) * 100000
            + np.floor(meta.lon.to_numpy() / cell_deg).astype(int))


def clean_cube(X, M, meta, channels, cell_deg=0.5, min_obs=15, abs_floor=0.10, dip_margin=0.20, extreme=0.99):
    """Returns (X_clean, M_clean, flags[N,T] bit-coded, stats). Raw arrays are never modified."""
    ndvi = X[:, :, channels.index("NDVI")]
    N, T = ndvi.shape
    flags = np.zeros((N, T), dtype=np.uint8)
    cells = cell_ids(meta, cell_deg)
    tested = 0
    for c in np.unique(cells):
        idx = np.where(cells == c)[0]
        sub = ndvi[idx]
        n_obs = np.isfinite(sub).sum(0)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            med = np.where(n_obs >= min_obs, np.nanmedian(sub, axis=0), np.nan)
        for t in np.where(np.isfinite(med))[0]:
            tested += int(n_obs[t])
            code = 0
            if med[t] < abs_floor:
                code = FLAG_LOW
            else:
                prev = [med[k] for k in range(max(0, t - 3), t) if np.isfinite(med[k])]
                nxt = [med[k] for k in range(t + 1, min(T, t + 4)) if np.isfinite(med[k])]
                if prev and nxt and med[t] < min(prev[-1], nxt[0]) - dip_margin:
                    code = FLAG_DIP
            if code:
                flags[idx[np.isfinite(sub[:, t])], t] |= code
    flags[np.isfinite(ndvi) & (np.abs(ndvi) >= extreme)] |= FLAG_EXTREME
    bad = flags > 0
    X2, M2 = X.copy(), M.copy()
    for ci in [channels.index(c) for c in S2_CH + ["NDVI_std"]]:
        X2[:, :, ci][bad] = np.nan
    M2[:, :, 0] &= ~bad
    n_obs_total = int(M[:, :, 0].sum())
    stats = {"s2_observed_before": n_obs_total, "s2_observed_after": int(M2[:, :, 0].sum()),
             "flag_low": int(((flags & FLAG_LOW) > 0).sum()), "flag_dip": int(((flags & FLAG_DIP) > 0).sum()),
             "flag_extreme": int(((flags & FLAG_EXTREME) > 0).sum()), "tested_share": tested / max(n_obs_total, 1)}
    return X2, M2, flags, stats
