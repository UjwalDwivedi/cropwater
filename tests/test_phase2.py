import re, shutil, subprocess, sys
from pathlib import Path
import numpy as np, pandas as pd, pytest
sys.path.insert(0, str(Path(__file__).parent)); sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import synth, fake_gee
from cropwater.config import load_config, season_windows
from cropwater import splits as S
from cropwater.data import load_dataset, fit_normalizer, normalize

ROOT = Path(__file__).resolve().parents[1]


def run(script, proj, *extra, ok=True):
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / script), "--root", str(proj), *extra], capture_output=True, text=True)
    if ok: assert r.returncode == 0, r.stdout + r.stderr
    return r


@pytest.fixture(scope="module")
def proj(tmp_path_factory):
    p = tmp_path_factory.mktemp("p2")
    shutil.copytree(ROOT / "configs", p / "configs")
    cfgtxt = (p / "configs/project.yaml").read_text()
    cfgtxt = re.sub(r"block_km: 10", "block_km: 2.5", cfgtxt); cfgtxt = re.sub(r"trials: 3000", "trials: 300", cfgtxt)
    (p / "configs/project.yaml").write_text(cfgtxt)
    synth.make(p / "data/raw/agrifieldnet")
    for s in ["01_build_fields.py", "02_audit_labels.py", "03_select_aoi.py"]: run(s, p)
    from _common import load_meta
    cfg = load_config(p); meta, _ = load_meta(p, cfg)
    fake_gee.write_fake(p, cfg, meta, season_windows(cfg))
    for s in ["13_assemble_cube.py", "16_clean_cube.py", "17_make_splits.py"]: run(s, p)
    return p


def test_cleaning_is_gentle_on_clean_data(proj):
    z, zc = np.load(proj / "data/processed/field_cube.npz"), np.load(proj / "data/processed/field_cube_clean.npz")
    before, after = z["M"][:, :, 0].sum(), zc["M"][:, :, 0].sum()
    assert after >= 0.99 * before                       # no fog in the fake data, so (almost) nothing masked
    assert np.array_equal(z["M"][:, :, 1], zc["M"][:, :, 1])   # radar untouched


def test_roles_partition_and_regions(proj):
    cfg = load_config(proj); sp = pd.read_parquet(proj / "splits/splits_v1.parquet")
    assert sp.field_id.is_unique and sp.role.notna().all()
    assert set(sp.role) <= {"pool", "test_spatial", "test_region", "buffer_dropped", "unlabelled_ssl", "unlabelled_heldout"}
    reg = sp[sp.role == "test_region"].region_id.unique()
    assert len(reg) == 1 and not sp[sp.role.isin(["pool", "test_spatial"])].region_id.eq(reg[0]).any()
    assert ((sp.class_idx == -1) == sp.role.str.startswith("unlabelled")).all()


def test_no_block_crosses_splits_or_folds(proj):
    sp = pd.read_parquet(proj / "splits/splits_v1.parquet")
    pool, ts = sp[sp.role == "pool"], sp[sp.role == "test_spatial"]
    assert not set(pool.block_id) & set(ts.block_id)
    per_fold = [set(pool[pool.fold == k].block_id) for k in range(5)]
    for i in range(5):
        for j in range(i + 1, 5): assert not per_fold[i] & per_fold[j]


def test_buffer_and_fold_balance(proj):
    cfg = load_config(proj); sp = pd.read_parquet(proj / "splits/splits_v1.parquet"); meta = pd.read_parquet(proj / "data/processed/field_meta.parquet")
    from cropwater.geo import lonlat_to_albers
    from scipy.spatial import cKDTree
    x, y = lonlat_to_albers(meta.lon.values, meta.lat.values); xy = np.c_[x, y]
    ts, pool = np.where(sp.role == "test_spatial")[0], np.where(sp.role == "pool")[0]
    assert (cKDTree(xy[ts]).query(xy[pool])[0] / 1000 >= cfg["splits"]["buffer_km"]).all()
    p = sp[sp.role == "pool"]
    assert p.fold.value_counts(normalize=True).min() > 0.10                      # no starved fold
    share = p.class_idx.value_counts(normalize=True)
    for k in range(5):
        fs = p[p.fold == k].class_idx.value_counts(normalize=True).reindex(share.index).fillna(0)
        assert (np.abs(fs - share)[share > 0.1] < 0.12).all()                    # big classes roughly stratified
    frac = (sp.role == "test_spatial").sum() / ((sp.role == "test_spatial") | (sp.role == "pool") | (sp.role == "buffer_dropped")).sum()
    assert 0.05 < frac < 0.30


def test_frozen_and_reproducible(proj):
    f = proj / "splits/splits_v1.parquet"; sha = (proj / "splits/splits_v1.sha256").read_text().strip()
    assert S.file_sha256(f) == sha
    assert run("17_make_splits.py", proj, ok=False).returncode != 0                # refuses to overwrite
    run("17_make_splits.py", proj, "--force")
    assert S.file_sha256(f) == sha                                                 # same seed -> identical file


def test_loader_and_train_only_normalisation(proj):
    d = load_dataset(proj); sp, cfg = d["splits"], d["cfg"]
    tr = S.train_idx(sp, 0, cfg["splits"]["buffer_km"])
    assert (sp.role.iloc[tr] == "pool").all() and (sp.fold.iloc[tr] != 0).all()
    assert (sp[f"d_fold0"].iloc[tr] >= cfg["splits"]["buffer_km"]).all()
    nx = fit_normalizer(d["X"], tr)
    Xn = normalize(d["X"], nx)
    assert np.isfinite(Xn).all()
    obs = np.isfinite(d["X"][tr][:, :, 10])
    assert abs(Xn[tr][:, :, 10][obs].mean()) < 0.05                                # train stats applied to train rows
