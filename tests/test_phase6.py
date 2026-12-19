import os, re, shutil, subprocess, sys
from pathlib import Path
import numpy as np, pandas as pd, pytest
sys.path.insert(0, str(Path(__file__).parent)); sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import synth, fake_gee
from cropwater.config import load_config, season_windows
from cropwater import stress as St

ROOT = Path(__file__).resolve().parents[1]; T = 25; t = np.arange(T)


def curves(peaks, rng, noise=0.03, amp=0.5):
    return np.stack([0.25 + amp * np.exp(-((t - p) ** 2) / (2 * 3.5 ** 2)) for p in peaks]) + rng.normal(0, noise, (len(peaks), T))


def fit(values, peaks, n_peers=None):
    N = len(values); kind = np.zeros(N, int); bins = St.aligned_bins(peaks, kind, T)
    ok = np.ones_like(values, bool); keys = np.full(N, 101)
    env = St.build_envelopes(values, ok, bins, keys, 0.10, 0.75, 20, 30); return env, bins, ok


def test_stress_scale_is_zero_at_healthy_one_at_poor_and_monotonic():
    rng = np.random.default_rng(0); peaks = np.full(500, 16); v = curves(peaks, rng)
    env, bins, ok = fit(v, peaks); ql, qh = env[101][bins[0, 12], 0], env[101][bins[0, 12], 1]
    probe = np.tile(np.linspace(ql - 0.2, qh + 0.2, 9)[:, None], (1, T)); pb = St.aligned_bins(np.full(9, 16), np.zeros(9, int), T)
    s, _ = St.stress_from_envelope(probe, np.ones_like(probe, bool), pb, np.full(9, 101), np.full(9, 199), env, 0.01)
    col = s[:, 12]
    assert col[0] == 1.0 and col[-1] == 0.0 and np.all(np.diff(col) <= 1e-12)


def test_sowing_date_differences_do_not_look_like_stress():
    rng = np.random.default_rng(1); peaks = rng.choice([13, 14, 15, 16, 17, 18, 19], 700); v = curves(peaks, rng); ok = np.ones_like(v, bool)
    sl = slice(8, 24); kind = np.zeros(700, int); res = {}
    for name, bins in [("aligned", St.aligned_bins(peaks, kind, T)), ("calendar", np.tile(np.arange(T), (700, 1)))]:
        env = St.build_envelopes(v, ok, bins, np.full(700, 101), 0.10, 0.75, 20, 30)
        s, _ = St.stress_from_envelope(v, ok, bins, np.full(700, 101), np.full(700, 199), env, 0.05)
        res[name] = {k: np.nanmean(s[peaks == p][:, sl]) for k, p in [("late", 19), ("early", 13), ("mid", 16)]}
    assert abs(res["aligned"]["late"] - res["aligned"]["mid"]) < 0.04 and abs(res["aligned"]["early"] - res["aligned"]["mid"]) < 0.04
    assert res["calendar"]["late"] - res["calendar"]["mid"] > 0.08          # contrast: aligning by calendar date would punish late-sown fields


def test_a_genuinely_poor_field_scores_higher_than_a_healthy_one():
    rng = np.random.default_rng(2); peaks = np.full(500, 16); v = curves(peaks, rng); env, bins, ok = fit(v, peaks)
    poor, good = v[:1] * 0.7, v[:1] * 1.15
    sp_, _ = St.stress_from_envelope(poor, ok[:1], bins[:1], np.array([101]), np.array([199]), env, 0.05)
    sg_, _ = St.stress_from_envelope(good, ok[:1], bins[:1], np.array([101]), np.array([199]), env, 0.05)
    assert np.nanmean(sp_[:, 10:20]) > np.nanmean(sg_[:, 10:20]) + 0.4 and np.nanmean(sp_[:, 10:20]) > 0.5


def test_small_peer_group_falls_back_to_the_crop_wide_envelope():
    rng = np.random.default_rng(3); peaks = np.full(400, 16); v = curves(peaks, rng)
    key_reg = np.where(np.arange(400) < 20, 102, 101); key_pool = np.full(400, 199)
    bins = St.aligned_bins(peaks, np.zeros(400, int), T); ok = np.ones_like(v, bool)
    env = {**St.build_envelopes(v, ok, bins, key_reg, 0.1, 0.75, 20, 60), **St.build_envelopes(v, ok, bins, key_pool, 0.1, 0.75, 20, 30)}
    assert 102 not in env and 101 in env and 199 in env                         # 20 fields < 60 peers: no regional envelope
    s, pooled = St.stress_from_envelope(v, ok, bins, key_reg, key_pool, env, 0.05)
    assert pooled[:20].all() and not pooled[20:].any() and np.isfinite(s[:20]).all()


def test_weather_validation_finds_planted_effect_and_not_a_null_one():
    rng = np.random.default_rng(4); n = 4000; blocks = rng.integers(0, 80, n); strata = rng.integers(0, 10, n)
    sm = rng.normal(0, 1, n); stress = -0.5 * sm + rng.normal(0, 1, n); null = rng.normal(0, 1, n)
    r, lo, hi, m = St.demeaned_spearman_block_boot(stress, sm, strata, blocks, 200)
    assert r < -0.3 and hi < 0 and m == n
    r0, lo0, hi0, _ = St.demeaned_spearman_block_boot(null, sm, strata, blocks, 200)
    assert lo0 < 0 < hi0


def run(script, proj, *extra):
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / script), "--root", str(proj), *extra], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-2500:]
    return r.stdout


@pytest.fixture(scope="module")
def proj(tmp_path_factory):
    p = tmp_path_factory.mktemp("p6"); shutil.copytree(ROOT / "configs", p / "configs")
    tx = (p / "configs/project.yaml").read_text()
    (p / "configs/project.yaml").write_text(re.sub(r"boot: 300", "boot: 40", re.sub(r"trials: 3000", "trials: 300", re.sub(r"block_km: 10", "block_km: 2.5", tx))))
    synth.make(p / "data/raw/agrifieldnet")
    for s in ["01_build_fields.py", "02_audit_labels.py", "03_select_aoi.py"]: run(s, p)
    from _common import load_meta
    cfg = load_config(p); meta, _ = load_meta(p, cfg); fake_gee.write_fake(p, cfg, meta, season_windows(cfg))
    for s in ["13_assemble_cube.py", "16_clean_cube.py", "17_make_splits.py", "30_growth_stages.py"]: run(s, p)
    return p


def check_saved_stress(npz, stages_npz):
    z, st = np.load(npz), np.load(stages_npz)
    s, c, stage = z["stress"], z["stress_class"], st["stage"]
    assert (z["field_id"] == st["field_id"]).all()
    assert np.nanmin(s) >= 0 and np.nanmax(s) <= 1
    assert np.isnan(s[~np.isin(stage, [2, 3, 4])]).all(), "stress given outside development/mid/late stages"
    assert ((c == -1) == ~np.isfinite(s)).all() and set(np.unique(c)) <= {-1, 0, 1, 2, 3}


def test_script_runs_and_outputs_are_consistent(proj):
    run("31_moisture_stress.py", proj)
    check_saved_stress(proj / "data/processed/stress.npz", proj / "data/processed/stages.npz")
    rep = (proj / "reports/phase6_stress.md").read_text()
    for needle in ["What it is not", "Validation 1", "Validation 2", "Stress classes by crop", "soil moisture (ERA5)"]:
        assert needle in rep, needle
    row = [l for l in rep.split("Validation 2")[1].splitlines() if l.startswith("| Wheat |")][0].split("|")
    assert float(row[2]) > 0.2, row                                  # planted radar tracks NDVI, so a working index must show the two sensors agreeing
    z = np.load(proj / "data/processed/stress.npz"); assert (z["source"] == 1).any() and (z["source"] == 0).any()    # radar fills optical gaps
    assert (proj / "reports/figures/phase6_stress_by_window.png").exists() and (proj / "reports/figures/phase6_examples.png").exists()


def test_real_stress_file_is_well_formed_if_present():
    base = Path(os.environ.get("CROPWATER_ROOT", ROOT)) / "data/processed"
    if not (base / "stress.npz").exists(): pytest.skip("run scripts/31_moisture_stress.py first")
    check_saved_stress(base / "stress.npz", base / "stages.npz")
