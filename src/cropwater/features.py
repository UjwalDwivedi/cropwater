"""Hand-crafted features for tabular models + sequence inputs for the LSTM.
Deliberately NO latitude/longitude, weather, field area or missing-data counts: those identify the
region, and region predicts crop in this dataset (see the missingness shortcut test)."""
from __future__ import annotations
import numpy as np
import pandas as pd
from scipy.ndimage import uniform_filter1d


def interp_time(A: np.ndarray) -> np.ndarray:
    """Linear interpolation over time for every (field, channel); rows with no data stay NaN."""
    out = A.astype(np.float32).copy(); N, T, C = A.shape; t = np.arange(T)
    for c in range(C):
        for i in range(N):
            v = A[i, :, c]; ok = np.isfinite(v)
            if ok.all(): continue
            out[i, :, c] = np.interp(t, t[ok], v[ok]) if ok.any() else np.nan
    return out


def phenology(ndvi: np.ndarray) -> pd.DataFrame:
    """Season shape from a gap-filled NDVI curve: peak, timing, duration, area, slopes, thirds."""
    bad = ~np.isfinite(ndvi).all(1)
    nd = np.nan_to_num(ndvi, nan=0.0)
    sm = uniform_filter1d(nd, size=3, axis=1, mode="nearest"); T = sm.shape[1]
    peak, pidx, mn = sm.max(1), sm.argmax(1), sm.min(1); amp = peak - mn
    above = sm >= (mn + 0.5 * amp)[:, None]
    sos = above.argmax(1); eos = T - 1 - above[:, ::-1].argmax(1)
    d = np.diff(sm, axis=1); a, b = T // 3, 2 * T // 3
    df = pd.DataFrame({"ndvi_peak": peak, "ndvi_peak_win": pidx, "ndvi_min": mn, "ndvi_amp": amp, "ndvi_sos": sos,
                       "ndvi_eos": eos, "ndvi_len": eos - sos, "ndvi_auc": sm.sum(1), "ndvi_up": d.max(1), "ndvi_down": d.min(1),
                       "ndvi_early": sm[:, :a].mean(1), "ndvi_mid": sm[:, a:b].mean(1), "ndvi_late": sm[:, b:].mean(1)})
    df[bad] = np.nan
    return df


def build_features(X: np.ndarray, channels: list[str]) -> dict[str, pd.DataFrame]:
    """Returns {'optical': df, 'sar': df, 'fused': df}; all gap-filled by interpolation, no NaN-routing tricks."""
    ix = {c: channels.index(c) for c in channels}
    T = X.shape[1]; a, b = T // 3, 2 * T // 3
    def series(names):
        arr = interp_time(X[:, :, [ix[n] for n in names]])
        return arr, pd.DataFrame(arr.reshape(len(X), -1), columns=[f"{n}_t{t:02d}" for t in range(T) for n in names])
    o_arr, o_df = series(["NDVI", "EVI", "NDWI", "B11"])
    pheno = phenology(o_arr[:, :, 0])
    optical = pd.concat([o_df, pheno], axis=1)
    s_arr, s_df = series(["VV_db", "VH_db", "VH_minus_VV_db"])
    vv, vh = s_arr[:, :, 0], s_arr[:, :, 1]
    summ = pd.DataFrame({"vh_peak": vh.max(1), "vh_peak_win": vh.argmax(1), "vv_peak": vv.max(1),
                         "vv_drop": vv[:, :a].mean(1) - vv[:, b:].mean(1), "vh_drop": vh[:, :a].mean(1) - vh[:, b:].mean(1),
                         "vv_early": vv[:, :a].mean(1), "vv_mid": vv[:, a:b].mean(1), "vv_late": vv[:, b:].mean(1),
                         "vh_early": vh[:, :a].mean(1), "vh_mid": vh[:, a:b].mean(1), "vh_late": vh[:, b:].mean(1)})
    sar = pd.concat([s_df, summ], axis=1)
    return {"optical": optical, "sar": sar, "fused": pd.concat([optical, sar], axis=1)}


def seq_inputs(X, M, channels, use, mode="interp"):
    """(N,T,C') sequence tensor for the LSTM.
    interp: gaps linearly filled, looks dense -> model cannot read the missing-data pattern directly.
    masked: gaps = NaN (zero after normalising) + two observation-mask channels (can leak region)."""
    idx = [channels.index(c) for c in use]
    A = X[:, :, idx].astype(np.float32)
    if mode == "interp":
        return interp_time(A), None
    return A, M.astype(np.float32)
