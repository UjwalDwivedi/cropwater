"""Phase 6: moisture-stress index = shortfall against HEALTHY PEERS (same crop, same region, same phenological time).
There are no stress labels, so this is a relative index: it flags fields that under-perform their peers at the same stage,
which includes (but is not limited to) water stress. A drought that hits every peer equally is invisible to it."""
from __future__ import annotations
import numpy as np
import pandas as pd
from scipy.stats import rankdata

HALF = 12; NB = 2 * HALF + 1


def aligned_bins(peak, kind, T, standing_kind=1):
    """Time relative to each field's own NDVI peak (so sowing-date differences cancel); standing crops use mid-season."""
    centre = np.where(np.asarray(kind) == standing_kind, T // 2, peak)
    return (np.clip(np.arange(T)[None, :] - centre[:, None], -HALF, HALF) + HALF).astype(int)


def build_envelopes(values, ok, bins, keys, q_low, q_high, min_n, min_peers):
    """{key: (NB,2) array of [q_low, q_high] per aligned bin}; keys = per-field group id."""
    out = {}
    for key in np.unique(keys[keys >= 0]):
        idx = np.where(keys == key)[0]
        if len(idx) < min_peers: continue
        v, o, b = values[idx], ok[idx], bins[idx]; E = np.full((NB, 2), np.nan)
        for j in range(NB):
            m = o & (b == j)
            if m.sum() >= min_n: E[j] = np.percentile(v[m], [100 * q_low, 100 * q_high])
        out[int(key)] = E
    return out


def stress_from_envelope(values, ok, bins, key_region, key_pool, env, floor):
    """Shortfall in [0,1]: 0 = at or above the peers' healthy level, 1 = at or below their 10th percentile.
    Returns (stress, used_pooled_envelope flag per field)."""
    s = np.full(values.shape, np.nan); pooled = np.zeros(len(values), bool)
    for kr in np.unique(key_region[key_region >= 0]):
        idx = np.where(key_region == kr)[0]
        E = env.get(int(kr))
        if E is None or np.isfinite(E[:, 0]).sum() < 8:
            E = env.get(int(key_pool[idx[0]])); pooled[idx] = True
        if E is None: continue
        ql, qh = E[bins[idx], 0], E[bins[idx], 1]
        raw = np.clip((qh - values[idx]) / np.maximum(qh - ql, floor), 0, 1)
        s[idx] = np.where(ok[idx] & np.isfinite(ql) & np.isfinite(qh), raw, np.nan)
    return s, pooled


def demeaned_spearman_block_boot(a, b, strata, blocks, B=300, seed=0):
    """Spearman of the within-stratum anomalies of a and b, with a block-bootstrap 95% interval (neighbouring fields are not independent)."""
    df = pd.DataFrame({"a": a, "b": b, "s": strata}); df = df[np.isfinite(df.a) & np.isfinite(df.b)]
    blk = np.asarray(blocks)[df.index.to_numpy()] if len(df) else np.array([])
    if len(df) < 50: return np.nan, np.nan, np.nan, len(df)
    ra = rankdata(df.a - df.groupby("s").a.transform("mean")); rb = rankdata(df.b - df.groupby("s").b.transform("mean"))
    def corr(w):
        sw = w.sum(); ma, mb = (w * ra).sum() / sw, (w * rb).sum() / sw
        return (w * (ra - ma) * (rb - mb)).sum() / np.sqrt((w * (ra - ma) ** 2).sum() * (w * (rb - mb) ** 2).sum())
    code = pd.factorize(blk)[0]; nb = code.max() + 1; rng = np.random.default_rng(seed)
    rho = corr(np.ones(len(ra)))
    bs = [corr(np.bincount(rng.integers(0, nb, nb), minlength=nb)[code].astype(float)) for _ in range(B)]
    return rho, np.nanpercentile(bs, 2.5), np.nanpercentile(bs, 97.5), len(ra)
