"""Checks on YOUR real data. Skipped automatically until the cube exists (scripts 01-13 done).

    pytest tests/test_real_data.py -v

Set CROPWATER_ROOT to test another project folder. Set CROPWATER_EXPECT_REAL_COUNTS=0 to skip the
AgriFieldNet-specific field counts (used when validating these checks against synthetic data).
"""
import json, os
from pathlib import Path
import numpy as np, pandas as pd, geopandas as gpd, pytest
from cropwater.config import load_config
from cropwater import processing as P

ROOT = Path(os.environ.get("CROPWATER_ROOT", Path(__file__).resolve().parents[1]))
PROC, INTERIM = ROOT / "data/processed", ROOT / "data/interim"
pytestmark = pytest.mark.skipif(not (PROC / "field_cube.npz").exists(),
                                reason="real cube not built yet (run scripts 01-13 first)")


@pytest.fixture(scope="module")
def d():
    z = np.load(PROC / "field_cube.npz")
    return dict(cfg=load_config(ROOT), X=z["X"], V=z["V"], M=z["M"], W=z["W"], ids=z["field_id"],
                man=json.load(open(PROC / "cube_manifest.json")), meta=pd.read_parquet(PROC / "field_meta.parquet"))


def ch(d, name): return d["X"][:, :, d["man"]["channels"].index(name)]


def test_phase0_field_counts_match_the_published_dataset():
    if os.environ.get("CROPWATER_EXPECT_REAL_COUNTS", "1") != "1":
        pytest.skip("synthetic data")
    f = gpd.read_parquet(INTERIM / "fields.parquet")
    assert len(f) == 7081 and (f.split == "train").sum() == 5551 and (f.split == "test").sum() == 1530
    assert int(f.usable.sum()) == 6044


def test_class_map_matches_cube_labels(d):
    cm = json.load(open(INTERIM / "class_map.json"))
    m = d["meta"]; lab = m[(m.split == "train") & (m.class_idx >= 0)]
    counts = lab.class_idx.map(lambda i: cm["classes"][i]).value_counts().to_dict()
    assert counts == cm["field_counts"]
    assert (m[m.split == "test"].class_idx == -1).all()          # test labels stay hidden


def test_raw_chunks_complete_and_clean(d):
    raw = INTERIM / "gee_raw"
    n_batches = len(P.make_batches(d["meta"], d["cfg"]["gee"]["batch_size"]))
    assert len(list(raw.glob("w*_b*.parquet"))) == len(d["man"]["windows"]) * n_batches
    assert not list(raw.glob("*.tmp")), "half-written chunk files left behind"


def test_cube_matches_metadata(d):
    assert d["X"].shape == (len(d["meta"]), 25, len(P.CHANNELS)) and d["man"]["channels"] == P.CHANNELS
    assert len(set(d["ids"])) == len(d["ids"]) and (d["ids"] == d["meta"].field_id.to_numpy()).all()


def test_season_in_cube_equals_config(d):
    cfg_start = str(d["cfg"]["season"]["start"])
    assert d["man"]["windows"][0][0] == cfg_start, "cube was built for a different season than the config says"


def test_nan_pattern_equals_observation_mask(d):
    s2 = [P.CHANNELS.index(c) for c in P.S2_CH]
    s1 = [P.CHANNELS.index(c) for c in ["VV_db", "VH_db", "VH_minus_VV_db"]]
    for idx, k in [(s2, 0), (s1, 1)]:
        sub = d["X"][:, :, idx]
        assert np.isnan(sub[~d["M"][:, :, k]]).all()                       # unobserved -> NaN
        assert np.isfinite(sub[d["M"][:, :, k]]).mean() > 0.999            # observed -> real numbers


def test_value_ranges_are_physical(d):
    lim = {"NDVI": (-1, 1), "EVI": (-1.5, 3), "NDWI": (-1, 1), "B4": (0, 1.5), "B8": (0, 1.5),
           "VV_db": (-40, 10), "VH_db": (-45, 5), "VH_minus_VV_db": (-30, 10)}
    for name, (lo, hi) in lim.items():
        a = ch(d, name)
        assert np.nanmin(a) >= lo and np.nanmax(a) <= hi, f"{name}: {np.nanmin(a):.2f}..{np.nanmax(a):.2f}"


def test_every_field_has_data_from_both_satellites(d):
    assert (d["M"][:, :, 0].sum(1) >= 1).all() and (d["M"][:, :, 1].sum(1) >= 1).all()
    assert d["M"][:, :, 0].mean() > 0.5 and d["M"][:, :, 1].mean() > 0.8


def test_weather_is_complete_and_plausible(d):
    W, wc = d["W"], d["man"]["wx_channels"]
    assert np.isfinite(W).all()
    assert (W[:, :, wc.index("rain_chirps_mm")] >= 0).all() and (W[:, :, wc.index("rain_era5_mm")] >= 0).all()
    et = W[:, :, wc.index("et0_mm")] / 8
    assert et.min() >= 0 and et.max() < 12
    assert (W[:, :, wc.index("tmax")] >= W[:, :, wc.index("tmin")]).all()
    assert 0 <= W[:, :, wc.index("sm1")].min() and W[:, :, wc.index("sm1")].max() <= 1


def test_crops_are_distinguishable(d):
    """Sanity floor, not a quality bar: inside ONE region, wheat must clearly out-green fallow."""
    names, m = d["man"]["classes"], d["meta"]; ndvi = ch(d, "NDVI")
    lab = ((m.split == "train") & (m.class_idx >= 0)).to_numpy(); cls, reg = m.class_idx.to_numpy(), m.region_id.to_numpy()
    iw, iff = names.index("Wheat"), names.index("Fallow")
    best = max(((min((lab & (cls == iw) & (reg == r)).sum(), (lab & (cls == iff) & (reg == r)).sum()), r) for r in np.unique(reg) if r >= 0))
    if best[0] < 30:
        pytest.skip("no region has 30+ wheat and fallow fields")
    def peak(i):
        sub = ndvi[lab & (cls == i) & (reg == best[1])]
        with np.errstate(all="ignore"):
            med = np.nanmedian(sub, axis=0); med[np.isfinite(sub).mean(0) < 0.4] = np.nan
        return np.nanmax(med)
    gap = peak(iw) - peak(iff)
    assert gap > 0.1, f"region {best[1]}: wheat peak NDVI only {gap:.2f} above fallow; labels/year/extraction suspect"


def test_cleaned_cube_is_gentle_and_clean(d):
    p = PROC / "field_cube_clean.npz"
    if not p.exists():
        pytest.skip("run scripts/16_clean_cube.py first")
    zc = np.load(p); i = d["man"]["channels"].index("NDVI")
    masked = 1 - zc["M"][:, :, 0].sum() / d["M"][:, :, 0].sum()
    assert masked < 0.05, f"cleaning masked {masked:.1%} of optical observations: too aggressive, inspect reports/phase1_cleaning.md"
    nd = zc["X"][:, :, i]
    assert (np.abs(nd[np.isfinite(nd)]) < 0.99).all()                      # no division artefacts left
    assert np.array_equal(d["M"][:, :, 1], zc["M"][:, :, 1])               # radar untouched


def test_splits_are_leak_free_and_frozen(d):
    cfg = d["cfg"]; f = ROOT / "splits" / f"splits_{cfg['splits']['version']}.parquet"
    if not f.exists():
        pytest.skip("run scripts/17_make_splits.py first")
    from cropwater import splits as S
    assert S.file_sha256(f) == (f.with_suffix(".sha256")).read_text().strip(), "splits file changed after freezing"
    sp = pd.read_parquet(f)
    assert (sp.field_id.to_numpy() == d["meta"].field_id.to_numpy()).all()
    pool, ts, tr = (sp[sp.role == r] for r in ["pool", "test_spatial", "test_region"])
    assert len(pool) and len(ts) and len(tr)
    assert not set(pool.block_id) & set(ts.block_id)                          # no 10 km block in both
    assert not set(pool.region_id) & set(tr.region_id) and not set(ts.region_id) & set(tr.region_id)
    folds = [set(pool[pool.fold == k].block_id) for k in range(cfg["splits"]["n_folds"])]
    assert all(not (folds[i] & folds[j]) for i in range(len(folds)) for j in range(i + 1, len(folds)))
    assert not sp[sp.role.isin(["test_spatial", "test_region", "unlabelled_heldout"])].use_for_ssl.any()
    assert ((sp.class_idx == -1) == sp.role.str.startswith("unlabelled")).all()
