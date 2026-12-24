"""Phase 7: FAO-56 crop water demand, effective rain, root-zone water balance and an irrigation advisory.

Everything here is pure numpy so it can be unit tested without the satellite cube.
Window = one 8-day step. Rain, ET0 and the fluxes are mm per window.

IMPORTANT modelling choice: no irrigation records exist, so the advisory comes from a SIMULATED best-practice schedule
(soil at field capacity at sowing, irrigate when the projected depletion would pass the readily available water).
It is a planning tool, not a measurement of what farmers did.
"""
from __future__ import annotations
import numpy as np

NOCROP, NONE, SOON, URGENT = -1, 0, 1, 2
STATUS_NAMES = {NOCROP: "no crop", NONE: "no irrigation needed", SOON: "irrigate soon", URGENT: "irrigate urgently"}
# phenology stage codes (match cropwater.phenology): OFF=0, INI=1, DEV=2, MID=3, LATE=4
OFF, INI, DEV, MID, LATE = 0, 1, 2, 3, 4


def interp_rows(values: np.ndarray, observed: np.ndarray) -> np.ndarray:
    """Linear interpolation across gaps per row; ends are held at the nearest observation; all-missing rows stay NaN."""
    out = np.full(values.shape, np.nan, np.float32); t = np.arange(values.shape[1])
    for i in range(len(values)):
        ok = observed[i] & np.isfinite(values[i])
        if ok.any(): out[i] = np.interp(t, t[ok], values[i, ok])
    return out


def effective_rain(rain: np.ndarray, min_window_mm: float, fraction: float) -> np.ndarray:
    """Share of an 8-day rain total that reaches the root zone."""
    r = np.nan_to_num(rain, nan=0.0)
    return np.where(r < min_window_mm, 0.0, fraction * r).astype(np.float32)


def kc_from_stage(stage: np.ndarray, kc_ini: float, kc_mid: float, kc_end: float):
    """FAO-56 crop-coefficient curve from the phenology stages.
    initial -> Kc_ini; development -> linear ramp Kc_ini->Kc_mid; mid -> Kc_mid; late -> linear ramp Kc_mid->Kc_end.
    Returns (kc, growth); growth in [0,1] drives root depth. Both are NaN outside the crop's initial..late windows."""
    ini, dev, mid, late = (stage == s for s in (INI, DEV, MID, LATE))
    kc = np.full(stage.shape, np.nan, np.float32); growth = np.full(stage.shape, np.nan, np.float32)
    kc[ini] = kc_ini; growth[ini] = 0.0; kc[mid] = kc_mid; growth[mid] = 1.0
    n_dev = np.maximum(dev.sum(1, keepdims=True), 1); f_dev = (np.cumsum(dev, 1) - 0.5) / n_dev
    kc[dev] = (kc_ini + (kc_mid - kc_ini) * f_dev)[dev]; growth[dev] = f_dev[dev]
    n_late = np.maximum(late.sum(1, keepdims=True), 1); f_late = (np.cumsum(late, 1) - 0.5) / n_late
    kc[late] = (kc_mid + (kc_end - kc_mid) * f_late)[late]; growth[late] = 1.0
    return kc, growth


def kc_from_ndvi(ndvi: np.ndarray, slope: float, offset: float, lo: float, hi: float) -> np.ndarray:
    """Crops without FAO stages (sugarcane): Kc follows canopy greenness, Kc = slope*(NDVI-offset), clipped. An approximation."""
    return np.clip(slope * (ndvi - offset), lo, hi).astype(np.float32)


def shift_harvest_earlier(stage: np.ndarray, k: int) -> np.ndarray:
    """Calendar-sensitivity scenario: the last k late-season windows of each field become off-season."""
    s = stage.copy()
    if k <= 0: return s
    for i in range(len(s)):
        idx = np.where(s[i] == LATE)[0]
        if len(idx): s[i, idx[-k:]] = OFF
    return s


def run_balance(kc, growth, active, et0, rain, awc, zr, p, eff_rain, soon_ratio=0.6, max_app=75.0, eff_app=0.6,
                irrigate=True, dr0_frac=0.0, window_days=8):
    """FAO-56 root-zone depletion balance per field, stepped by 8-day window.

    kc, growth, active, et0, rain: (N,T).  awc: (N,) mm per m.  zr: (N,2) min/max root depth (m).  p: (N,) depletion fraction.
    Per window: ETc = Kc*ET0; Pe = effective rain; ETa = Ks*ETc (Ks<1 once depletion passes the readily available water RAW);
    projected end depletion D = Dr + ETa - Pe. ratio = D/RAW. ratio>=1 -> urgent (irrigation due this window), >=soon_ratio -> soon.
    With irrigate=True a due window applies min(D, max_app) of NET water (refilling toward field capacity).
    Identity (checked by a test): Dr_end - Dr_start = -Pe + ETa + DP - irrigation_net.
    """
    N, T = kc.shape; pe_all = effective_rain(rain, **eff_rain) if isinstance(eff_rain, dict) else eff_rain
    names = ["etc", "pe", "eta", "dr_start", "dr_end", "ratio", "irr_net", "irr_gross", "dp", "taw", "raw"]
    out = {k: np.full((N, T), np.nan, np.float32) for k in names}; status = np.full((N, T), NOCROP, np.int8)
    Dr = np.zeros(N); started = np.zeros(N, bool)
    for t in range(T):
        act = active[:, t]
        if not act.any(): continue
        g = np.nan_to_num(growth[:, t], nan=1.0)
        taw = awc * (zr[:, 0] + (zr[:, 1] - zr[:, 0]) * g)
        etc = np.where(act, np.nan_to_num(kc[:, t]) * et0[:, t], 0.0)
        raw = np.clip(p + 0.04 * (5.0 - etc / window_days), 0.1, 0.8) * taw          # FAO-56 adjustment of p for high evaporative demand
        first = act & ~started; Dr = np.where(first, dr0_frac * raw, Dr); started |= act
        Dr = np.minimum(Dr, taw)
        ks = np.where(Dr > raw, np.clip((taw - Dr) / np.maximum(taw - raw, 1e-6), 0.0, 1.0), 1.0)
        eta = ks * etc; pe = pe_all[:, t]
        D = Dr + eta - pe
        dp = np.maximum(-D, 0.0); D = np.maximum(D, 0.0)
        excess = np.maximum(D - taw, 0.0); eta = eta - excess; D = np.minimum(D, taw)    # cannot lose more water than the root zone holds
        ratio = D / np.maximum(raw, 1e-6)
        due = act & (ratio >= 1.0)
        irr = np.where(due & irrigate, np.minimum(D, max_app), 0.0)
        Dr_new = D - irr
        st = np.where(ratio >= 1.0, URGENT, np.where(ratio >= soon_ratio, SOON, NONE)).astype(np.int8)
        status[:, t] = np.where(act, st, NOCROP)
        for k, v in dict(etc=etc, pe=pe, eta=eta, dr_start=Dr, dr_end=Dr_new, ratio=ratio, irr_net=irr, irr_gross=irr / eff_app,
                         dp=dp, taw=taw, raw=raw).items():
            out[k][:, t] = np.where(act, v, np.nan)
        Dr = np.where(act, Dr_new, Dr)
    out["status"] = status
    return out


def crop_inputs(stage, ndvi_interp, cfg_crop: dict):
    """Kc, growth and the active-window mask for one crop's fields."""
    if cfg_crop.get("method") == "ndvi":
        kc = kc_from_ndvi(ndvi_interp, cfg_crop["ndvi_slope"], cfg_crop["ndvi_offset"], *cfg_crop["kc_range"])
        return kc, np.ones_like(kc), np.isfinite(kc)
    kc, growth = kc_from_stage(stage, *cfg_crop["kc"])
    return kc, growth, np.isfinite(kc)


def seasonal_summary(res: dict) -> dict:
    """Per-field season totals (mm) from run_balance output."""
    s = lambda k: np.nansum(res[k], 1)
    n_irr = np.nansum(res["irr_net"] > 0, 1)
    return dict(etc=s("etc"), pe=s("pe"), eta=s("eta"), net_req=np.nansum(np.maximum(res["etc"] - res["pe"], 0), 1),
                irr_net=s("irr_net"), irr_gross=s("irr_gross"), n_irrigations=n_irr, active_windows=np.isfinite(res["etc"]).sum(1))
