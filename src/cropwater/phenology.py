"""Phase 5: growth stages from the NDVI curve, in the four FAO-56 stages used for crop coefficients
(initial, development, mid-season, late-season) plus off-season. Retrospective: uses the whole season."""
from __future__ import annotations
import numpy as np
from scipy.ndimage import uniform_filter1d
from .features import interp_time

UNKNOWN, OFF, INI, DEV, MID, LATE = -1, 0, 1, 2, 3, 4
STAGE_NAMES = {UNKNOWN: "unknown", OFF: "off-season", INI: "initial", DEV: "development", MID: "mid-season", LATE: "late-season"}
INVALID, CYCLE, STANDING, BARE = -1, 0, 1, 2
KIND_NAMES = {INVALID: "too few observations", CYCLE: "crop cycle", STANDING: "standing crop (flat, green)", BARE: "no crop cycle (flat, low)"}


def gapfill_smooth(ndvi: np.ndarray, observed: np.ndarray, min_obs: int):
    """ndvi (N,T) with NaN where unobserved -> smoothed, gap-filled curve + validity flag."""
    arr = interp_time(ndvi[:, :, None])[:, :, 0]
    ok = np.isfinite(arr).all(1) & (observed.sum(1) >= min_obs)
    return uniform_filter1d(np.nan_to_num(arr), size=3, axis=1, mode="nearest"), ok


def calendar_one(nd: np.ndarray, min_amp: float, standing: float):
    """Key windows of one season: (kind, sowing proxy m, 30% cover, 75% cover, peak, end of mid, harvest proxy)."""
    T = len(nd); pk, lo = nd.max(), nd.min()
    p = int(np.median(np.where(nd >= lo + 0.9 * (pk - lo))[0]))          # centre of the peak plateau
    m = int(np.argmin(nd[:p + 1])); pre = nd[m]; amp = pk - pre          # sowing ~ the pre-season minimum
    if amp < min_amp:
        declining = nd[:3].mean() - nd[-3:].mean() >= 2 * min_amp      # previous crop senescing, no new cycle (e.g. rice stubble)
        return (STANDING if (nd.mean() >= standing and not declining) else BARE, 0, 0, 0, p, T - 1, T - 1)
    first = lambda frac: m + int(np.argmax(nd[m:p + 1] >= pre + frac * amp))
    i30, i75 = first(0.30), first(0.75)
    post = nd[p:].min(); damp = pk - post
    if damp > 0.05:
        below = np.where(nd[p:] < post + 0.75 * damp)[0]
        j75 = p + (int(below[0]) - 1 if below.size else T - 1 - p)       # end of mid-season: first sustained fall below 75%
        after = np.where(nd[j75 + 1:] <= post + 0.2 * damp)[0]
        eos = j75 + 1 + int(after[0]) if after.size else T - 1           # harvest proxy: NDVI back near its post-harvest level
    else:
        j75 = eos = T - 1
    return (CYCLE, m, i30, i75, p, j75, eos)


def stages_for_field(kind, m, i30, i75, p, j75, eos, T):
    st = np.full(T, OFF, np.int8); fr = np.zeros(T, np.float32)
    if kind == INVALID: return np.full(T, UNKNOWN, np.int8), fr
    if kind == STANDING: return np.full(T, MID, np.int8), fr
    if kind == BARE: return st, fr
    for t in range(T):
        if t < m: continue
        if t < i30: st[t] = INI
        elif t < i75: st[t] = DEV; fr[t] = (t - i30) / max(i75 - i30, 1)
        elif t <= j75: st[t] = MID
        elif t <= eos: st[t] = LATE; fr[t] = (t - j75) / max(eos - j75, 1)
    return st, fr


def detect_stages(ndvi, observed, min_obs=4, min_amp=0.15, standing=0.40, peak_obs_frac=0.5):
    """Returns stage (N,T) int8, frac (N,T) float32 (progress inside development / late), calendar dict of arrays."""
    nd, ok = gapfill_smooth(ndvi, observed, min_obs); N, T = nd.shape
    stage = np.zeros((N, T), np.int8); frac = np.zeros((N, T), np.float32)
    cal = {k: np.zeros(N, int) for k in ["kind", "sow", "i30", "i75", "peak", "j75", "eos"]}
    reliable = np.zeros(N, bool); pof = np.zeros(N, np.float32)
    for i in range(N):
        c = calendar_one(nd[i], min_amp, standing) if ok[i] else (INVALID, 0, 0, 0, 0, T - 1, T - 1)
        for k, v in zip(cal, c): cal[k][i] = v
        stage[i], frac[i] = stages_for_field(*c, T)
        lo, hi = max(0, c[4] - 2), min(T, c[4] + 3)
        pof[i] = observed[i, lo:hi].mean() if c[0] != INVALID else 0.0
        reliable[i] = ok[i] and (pof[i] >= peak_obs_frac if c[0] == CYCLE else observed[i].mean() >= peak_obs_frac)
    cal["reliable"], cal["peak_obs_frac"], cal["n_obs"] = reliable, pof, observed.sum(1)
    return stage, frac, cal
