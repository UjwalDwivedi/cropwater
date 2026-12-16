import json, shutil, subprocess, sys
from pathlib import Path
import numpy as np, pandas as pd, pytest
sys.path.insert(0, str(Path(__file__).parent)); sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import synth, fake_gee
from cropwater.config import load_config, season_windows
from cropwater import processing as P

ROOT = Path(__file__).resolve().parents[1]


def run(script, proj, *extra):
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / script), "--root", str(proj), *extra], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout


@pytest.fixture(scope="module")
def proj(tmp_path_factory):
    p = tmp_path_factory.mktemp("p1")
    shutil.copytree(ROOT / "configs", p / "configs")
    synth.make(p / "data/raw/agrifieldnet")
    for s in ["01_build_fields.py", "02_audit_labels.py", "03_select_aoi.py"]:
        run(s, p)
    return p


def test_et0_matches_fao56_worked_example():
    es = (P.sat_vp(21.5) + P.sat_vp(12.3)) / 2           # FAO-56 Example 18 (Brussels)
    assert abs(float(P.et0_pm(16.9, es, 1.409, 2.078, 13.28, 100.1)) - 3.9) < 0.1


def test_windows_and_year_shift():
    cfg = load_config(ROOT)
    w = season_windows(cfg); w1 = season_windows(cfg, 1)
    assert len(w) == 25 and len(w1) == 25 and w1[0][0].year == w[0][0].year + 1
    assert (w[1][0] - w[0][0]).days == 8


def test_batches_cover_every_field_once(proj):
    cfg = load_config(proj)
    from _common import load_meta
    meta, buf = load_meta(proj, cfg)
    b = P.make_batches(meta, 300)
    allids = np.concatenate(b)
    assert len(allids) == len(meta) == len(set(allids)) and max(len(x) for x in b) <= 300
    assert set(buf.field_id) == set(meta.field_id)


def test_manifest_blocks_mixed_settings(tmp_path):
    P.check_manifest(tmp_path / "r", {"season": ["2021", "2022"]})
    P.check_manifest(tmp_path / "r", {"season": ["2021", "2022"]})        # same settings: fine
    with pytest.raises(RuntimeError):
        P.check_manifest(tmp_path / "r", {"season": ["2020", "2021"]})


def test_full_assembly_and_qa(proj):
    cfg = load_config(proj)
    from _common import load_meta
    meta, _ = load_meta(proj, cfg)
    fake_gee.write_fake(proj, cfg, meta, season_windows(cfg))
    out = run("13_assemble_cube.py", proj)
    assert "X (" in out
    z = np.load(proj / "data/processed/field_cube.npz")
    X, M = z["X"], z["M"]
    man = json.load(open(proj / "data/processed/cube_manifest.json"))
    assert X.shape == (len(meta), 25, len(P.CHANNELS)) and z["W"].shape[2] == len(P.WX_CHANNELS)
    ci = man["channels"].index("NDVI")
    assert np.isnan(X[:, :, ci][~M[:, :, 0]]).all() and np.isfinite(X[:, :, ci][M[:, :, 0]]).all()   # masked where unobserved
    vv = X[:, :, man["channels"].index("VV_db")]
    assert abs(np.nanmean(vv) - (-12 + 10 * np.log10(1.1))) < 1.0                                # linear -> dB
    assert 0.8 < M[:, :, 0].mean() < 0.95                                                         # ~12% fake clouds
    et = z["W"][:, :, man["wx_channels"].index("et0_mm")] / 8
    assert 1.5 < np.nanmean(et) < 5
    qa = run("14_qa_report.py", proj)
    assert "- WARN:" not in qa, qa
    assert (proj / "reports/figures/class_curves.png").exists()


def test_missing_chunks_are_reported(proj):
    cfg = load_config(proj)
    from _common import load_meta
    meta, _ = load_meta(proj, cfg)
    raw = proj / "data/interim/gee_raw"
    victim = sorted(raw.glob("w05_b*.parquet"))[0]; victim.rename(victim.with_suffix(".bak"))
    try:
        r = subprocess.run([sys.executable, str(ROOT / "scripts/13_assemble_cube.py"), "--root", str(proj)], capture_output=True, text=True)
        assert r.returncode != 0 and "missing" in (r.stdout + r.stderr)
    finally:
        victim.with_suffix(".bak").rename(victim)


def test_diagnostics_script_runs(proj):
    out = run("15_diagnose_cube.py", proj)
    assert "Missingness shortcut" in out and (proj / "reports/figures/coverage_by_region.png").exists()