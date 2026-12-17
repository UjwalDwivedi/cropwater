import re, shutil, subprocess, sys
from pathlib import Path
import numpy as np, pandas as pd, pytest
sys.path.insert(0, str(Path(__file__).parent)); sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import synth, fake_gee
from cropwater.config import load_config, season_windows
from cropwater import features as Fe

ROOT = Path(__file__).resolve().parents[1]


def run(script, proj, *extra):
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / script), "--root", str(proj), *extra], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-2500:]
    return r.stdout


@pytest.fixture(scope="module")
def proj(tmp_path_factory):
    p = tmp_path_factory.mktemp("p3")
    shutil.copytree(ROOT / "configs", p / "configs")
    t = (p / "configs/project.yaml").read_text()
    (p / "configs/project.yaml").write_text(re.sub(r"trials: 3000", "trials: 300", re.sub(r"block_km: 10", "block_km: 2.5", t)))
    synth.make(p / "data/raw/agrifieldnet")
    for s in ["01_build_fields.py", "02_audit_labels.py", "03_select_aoi.py"]: run(s, p)
    from _common import load_meta
    cfg = load_config(p); meta, _ = load_meta(p, cfg)
    fake_gee.write_fake(p, cfg, meta, season_windows(cfg))
    for s in ["13_assemble_cube.py", "16_clean_cube.py", "17_make_splits.py"]: run(s, p)
    return p


def test_interpolation_fills_gaps_and_keeps_all_nan_rows():
    A = np.array([[[1.0], [np.nan], [3.0]], [[np.nan], [np.nan], [np.nan]]], dtype=np.float32)
    out = Fe.interp_time(A)
    assert out[0, 1, 0] == 2.0 and np.isnan(out[1]).all()


def test_phenology_finds_peak_and_season():
    t = np.arange(25); nd = (0.2 + 0.5 * np.exp(-((t - 15) ** 2) / 18.0))[None, :]
    ph = Fe.phenology(nd)
    assert ph.ndvi_peak_win.iloc[0] in (14, 15, 16) and 0.6 < ph.ndvi_peak.iloc[0] < 0.75 and 4 < ph.ndvi_len.iloc[0] < 14


def test_baselines_run_and_learn_crops_not_regions(proj):
    out = run("20_run_baselines.py", proj, "--fast")
    rep = (proj / "reports/phase3_baselines.md").read_text()
    for needle in ["region prior", "RF fused", "XGB fused", "LSTM fused (interp)", "LSTM fused (masked)", "Missing-data shortcut"]:
        assert needle in rep, needle
    m = re.search(r"\| RF fused \| ([0-9.]+) \| ([0-9.]+) \| ([0-9.]+) \|", rep)
    f1_rf = float(m.group(3)); m2 = re.search(r"\| region prior \| ([0-9.]+) \| ([0-9.]+) \| ([0-9.]+) \|", rep)
    assert f1_rf > float(m2.group(3)) + 0.2, "RF on crop signal must clearly beat the region prior on synthetic data"
    assert f1_rf > 0.8
    for f in ["phase3_models.png", "phase3_confusion.png"]:
        assert (proj / "reports/figures" / f).exists()


def test_oof_probabilities_valid_and_only_pool_predicted(proj):
    sp = pd.read_parquet(proj / "splits/splits_v1.parquet")
    z = np.load(next((proj / "data/processed").glob("oof_LSTM_fused_interp.npz")))
    p = z["proba"]; pool = (sp.role == "pool").to_numpy()
    assert np.allclose(p[pool].sum(1), 1, atol=1e-4) and np.isnan(p[~pool]).all()


def test_only_flag_reuses_earlier_models(proj):
    run("20_run_baselines.py", proj, "--fast", "--only", "RF fused")
    rep = (proj / "reports/phase3_baselines.md").read_text()
    assert "LSTM fused (interp)" in rep and "XGB fused" in rep and "RF fused" in rep   # others came from the cache
