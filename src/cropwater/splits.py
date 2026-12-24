"""Phase 2: leak-free splits. Unit = field. Whole 10 km blocks stay together; one region is held out."""
from __future__ import annotations
import hashlib
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree
from .geo import lonlat_to_albers


def pick_test_region(meta: pd.DataFrame, min_fields=200) -> int:
    g = meta[meta.region_id >= 0].groupby("region_id").agg(n=("field_id", "size"), lon=("lon", "mean"))
    return int(g[g.n >= min_fields].lon.idxmin())          # westmost = Rajasthan in the real data


def block_ids(meta: pd.DataFrame, block_km: float) -> np.ndarray:
    x, y = lonlat_to_albers(meta.lon.values, meta.lat.values)
    s = block_km * 1000.0
    return np.array([f"{int(a // s)}_{int(b // s)}" for a, b in zip(x, y)])


def assign_groups(groups: np.ndarray, y: np.ndarray, n_classes: int, fractions, trials=3000, seed=42):
    """Stratified GROUP split. Greedy assignment of whole groups to the split whose class mix stays
    closest to target, with random restarts; returns the best assignment (index per field)."""
    ug, inv = np.unique(groups, return_inverse=True)
    G, K = len(ug), len(fractions)
    cnt = np.zeros((G, n_classes)); np.add.at(cnt, (inv, y), 1)
    total = cnt.sum(0); fr = np.asarray(fractions, float) / np.sum(fractions)
    target = fr[:, None] * total[None, :]
    rng = np.random.default_rng(seed)
    best, best_cost = None, np.inf
    for _ in range(trials):
        order = np.argsort(-(cnt.sum(1) + rng.random(G) * 2.0))      # big groups first, random tie-breaks
        cur = np.zeros((K, n_classes)); assign = np.zeros(G, int)
        for g in order:
            # change in deviation from target if group g joins split k (comparing absolute deviations
            # instead of their change over-fills the smallest split when fractions are unequal)
            cost = [((np.abs(cur[k] + cnt[g] - target[k]) - np.abs(cur[k] - target[k])) / np.maximum(total, 1)).sum()
                    for k in range(K)]
            k = int(np.argmin(cost)); assign[g] = k; cur[k] += cnt[g]
        c = (np.abs(cur - target) / np.maximum(total, 1)).sum()
        if c < best_cost: best, best_cost = assign.copy(), c
    return best[inv], best_cost


def make_splits(meta: pd.DataFrame, n_classes: int, cfg_s: dict) -> pd.DataFrame:
    m = meta.reset_index(drop=True).copy()
    m["block_id"] = block_ids(m, cfg_s["block_km"])
    labelled = ((m.split == "train") & (m.class_idx >= 0)).to_numpy()
    test_reg = pick_test_region(m)
    role = np.where(labelled, "pool", "unlabelled").astype(object)   # object dtype: a fixed-width str array silently truncates labels
    in_reg = (m.region_id == test_reg).to_numpy()
    role[labelled & in_reg] = "test_region"

    pool = np.where(role == "pool")[0]
    a, _ = assign_groups(m.block_id.values[pool], m.class_idx.values[pool], n_classes,
                         [1 - cfg_s["test_frac"], cfg_s["test_frac"]], cfg_s["trials"], cfg_s["seed"])
    role[pool[a == 1]] = "test_spatial"

    # buffer: drop pool fields too close to a held-out spatial-test field
    x, y = lonlat_to_albers(m.lon.values, m.lat.values); xy = np.c_[x, y]
    ts = np.where(role == "test_spatial")[0]
    pool = np.where(role == "pool")[0]
    d_ts = cKDTree(xy[ts]).query(xy[pool])[0] / 1000.0
    role[pool[d_ts < cfg_s["buffer_km"]]] = "buffer_dropped"

    pool = np.where(role == "pool")[0]
    f, _ = assign_groups(m.block_id.values[pool], m.class_idx.values[pool], n_classes,
                         [1] * cfg_s["n_folds"], cfg_s["trials"], cfg_s["seed"] + 1)
    m["fold"] = -1; m.loc[pool, "fold"] = f

    # distance (km) from every field to the nearest pool field of each fold -> per-fold training buffer
    for k in range(cfg_s["n_folds"]):
        ids = pool[f == k]
        m[f"d_fold{k}"] = cKDTree(xy[ids]).query(xy)[0] / 1000.0

    unl = np.where(role == "unlabelled")[0]
    held_blocks = set(m.block_id[role == "test_spatial"])
    held = in_reg[unl] | np.isin(m.block_id.values[unl], list(held_blocks))
    role[unl[held]] = "unlabelled_heldout"; role[unl[~held]] = "unlabelled_ssl"
    m["role"] = role
    valid = {"pool", "test_spatial", "test_region", "buffer_dropped", "unlabelled_ssl", "unlabelled_heldout"}
    assert set(role) <= valid, f"unexpected roles {set(role) - valid}"
    sizes = pd.Series(role).value_counts()
    for need, minimum in [("pool", 100), ("test_spatial", 50), ("test_region", 50)]:
        if sizes.get(need, 0) < minimum:
            raise RuntimeError(f"split '{need}' has only {sizes.get(need, 0)} fields: {sizes.to_dict()}. Adjust block_km/test_frac/seed.")
    m["use_for_ssl"] = np.isin(role, ["pool", "unlabelled_ssl", "buffer_dropped"])
    return m[["field_id", "region_id", "block_id", "class_idx", "role", "fold", "use_for_ssl"] + [f"d_fold{k}" for k in range(cfg_s["n_folds"])]]


def train_idx(sp: pd.DataFrame, fold: int, buffer_km: float) -> np.ndarray:
    """Row indices usable for training when `fold` is the validation fold (with a spatial buffer)."""
    ok = (sp.role == "pool") & (sp.fold != fold) & (sp[f"d_fold{fold}"] >= buffer_km)
    return np.where(ok)[0]


def file_sha256(path) -> str:
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def ssl_rows(sp: pd.DataFrame, fold: int, buffer_km: float) -> np.ndarray:
    """Fields whose INPUTS (never labels) may be used for self-supervised pretraining while `fold` is the validation fold:
    allowed for pretraining, not in the validation fold, and at least buffer_km away from every validation field
    (the same protocol as the supervised training set)."""
    ok = sp.use_for_ssl.to_numpy() & ~((sp.role == "pool") & (sp.fold == fold)).to_numpy() & (sp[f"d_fold{fold}"].to_numpy() >= buffer_km)
    return np.where(ok)[0]


def check_training_rows(sp: pd.DataFrame, rows) -> None:
    """Hard guard for the final fit: only pool fields may be used for training or normalisation."""
    bad = sp.role.iloc[np.asarray(rows)].ne("pool")
    if bad.any():
        raise RuntimeError(f"{int(bad.sum())} non-pool fields (roles {sorted(sp.role.iloc[np.asarray(rows)][bad].unique())}) entered training: the test sets must stay unseen")
