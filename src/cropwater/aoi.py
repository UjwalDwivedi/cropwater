"""Pick the pilot AOI: densest, most class-balanced size x size window of labelled fields."""
from __future__ import annotations
import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import box

from .geo import INDIA_ALBERS


def _window_sums(C: np.ndarray, k: int) -> np.ndarray:
    K, nx, ny = C.shape
    if nx < k or ny < k:
        C = np.pad(C, ((0, 0), (0, max(0, k - nx)), (0, max(0, k - ny))))
    P = np.pad(C.cumsum(1).cumsum(2), ((0, 0), (1, 0), (1, 0)))
    return P[:, k:, k:] - P[:, :-k, k:] - P[:, k:, :-k] + P[:, :-k, :-k]


def rank_windows(x, y, cls, n_classes, size_km=30, stride_km=10, min_fields=300,
                 min_classes=3, class_min=20, command_albers=None,
                 min_command_overlap=0.0, n_candidates=5):
    """x, y in metres (Albers); cls = final class index per labelled field."""
    cell = stride_km * 1000.0
    k = int(round(size_km / stride_km))
    xmin, ymin = x.min(), y.min()
    ix = ((x - xmin) // cell).astype(int)
    iy = ((y - ymin) // cell).astype(int)
    C = np.zeros((n_classes, ix.max() + 1, iy.max() + 1), dtype=np.int64)
    np.add.at(C, (cls, ix, iy), 1)
    W = _window_sums(C, k)
    total = W.sum(0)
    n_cls = (W >= class_min).sum(0)
    p = W / np.maximum(total, 1)
    with np.errstate(divide="ignore", invalid="ignore"):
        H = -np.nansum(np.where(p > 0, p * np.log(p), 0), axis=0) / np.log(max(n_classes, 2))
    score = np.sqrt(total) * H
    ok = (total >= min_fields) & (n_cls >= min_classes)
    score = np.where(ok, score, -1.0)

    order = np.dstack(np.unravel_index(np.argsort(-score, axis=None), score.shape))[0]
    rows, chosen = [], []
    for i, j in order:
        if score[i, j] <= 0:
            break
        x0, y0 = xmin + i * cell, ymin + j * cell
        cx, cy = x0 + size_km * 500, y0 + size_km * 500
        if any(np.hypot(cx - a, cy - b) < size_km * 800 for a, b in chosen):
            continue  # skip near-duplicates of better windows
        win = box(x0, y0, x0 + size_km * 1000, y0 + size_km * 1000)
        ov = 0.0
        if command_albers is not None:
            ov = win.intersection(command_albers).area / win.area
            if ov < min_command_overlap:
                continue
        chosen.append((cx, cy))
        r = {"x0": x0, "y0": y0, "n_fields": int(total[i, j]), "n_classes_ge_min": int(n_cls[i, j]),
             "balance_H": float(H[i, j]), "score": float(score[i, j] * (0.5 + ov)),
             "command_overlap": float(ov), "geometry": win}
        for c in range(n_classes):
            r[f"class_{c}"] = int(W[c, i, j])
        rows.append(r)
        if len(rows) >= n_candidates * 3:
            break
    df = pd.DataFrame(rows)
    if df.empty:
        return gpd.GeoDataFrame(df, geometry="geometry", crs=INDIA_ALBERS)
    df = df.sort_values("score", ascending=False).head(n_candidates).reset_index(drop=True)
    df.insert(0, "rank", df.index + 1)
    return gpd.GeoDataFrame(df, geometry="geometry", crs=INDIA_ALBERS)
