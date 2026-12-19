import os, re, shutil, subprocess, sys
from pathlib import Path
import numpy as np, pandas as pd, pytest
sys.path.insert(0, str(Path(__file__).parent)); sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import synth, fake_gee
from cropwater.config import load_config, season_windows
from cropwater import phenology as Ph

ROOT = Path(__file__).resolve().parents[1]
T = 25; t = np.arange(T)
wheat = (0.25 + 0.5 * np.exp(-((t - 16) ** 2) / (2 * 3.5 ** 2)))[None, :]
ALL = np.ones((1, T), bool)


def test_stage_order_and_peak_inside_mid_season():
    st, fr, cal = Ph.detect_stages(wheat, ALL)
    s = st[0].tolist()
    assert s[0] == Ph.INI and s[-1] == Ph.OFF
    assert s[int(cal["peak"][0])] == Ph.MID
    act = [x for x in s if x != Ph.OFF]; assert act == sorted(act)
    assert set(act) == {Ph.INI, Ph.DEV, Ph.MID, Ph.LATE}
    assert ((fr >= 0) & (fr <= 1)).all() and cal["reliable"][0]
    assert np.all(np.diff(fr[0][st[0] == Ph.DEV]) >= 0)               # progress inside a stage only goes forward


def test_flat_high_is_standing_crop_and_flat_low_is_bare():
    cane = np.full((1, T), 0.6) + 0.02 * np.sin(t / 3); fallow = np.full((1, T), 0.18)
    s1, _, c1 = Ph.detect_stages(cane, ALL); s2, _, c2 = Ph.detect_stages(fallow, ALL)
    assert c1["kind"][0] == Ph.STANDING and (s1 == Ph.MID).all()
    assert c2["kind"][0] == Ph.BARE and (s2 == Ph.OFF).all()


def test_declining_series_has_no_crop_cycle():                         # post-kharif stubble greening down, nothing sown
    dec = np.linspace(0.8, 0.3, T)[None, :]
    st, _, cal = Ph.detect_stages(dec, ALL)
    assert cal["kind"][0] == Ph.BARE and (st == Ph.OFF).all()


def test_too_few_observations_is_unknown_not_guessed():
    obs = np.zeros((1, T), bool); obs[0, [3, 9]] = True
    nd = np.where(obs, wheat, np.nan)
    st, _, cal = Ph.detect_stages(nd, obs)
    assert cal["kind"][0] == Ph.INVALID and (st == Ph.UNKNOWN).all() and not cal["reliable"][0]


def test_peak_in_a_cloud_gap_is_flagged_unreliable_and_calendar_is_robust_elsewhere():
    obs = ALL.copy(); obs[0, 14:19] = False                              # fog hides the whole peak
    st, _, cal = Ph.detect_stages(np.where(obs, wheat, np.nan), obs)
    assert not cal["reliable"][0]
    obs2 = ALL.copy(); obs2[0, 3:7] = False                             # gap far from the peak
    _, _, cal2 = Ph.detect_stages(np.where(obs2, wheat, np.nan), obs2); _, _, cal0 = Ph.detect_stages(wheat, ALL)
    assert cal2["reliable"][0] and abs(int(cal2["peak"][0]) - int(cal0["peak"][0])) <= 1 and abs(int(cal2["eos"][0]) - int(cal0["eos"][0])) <= 1


def test_sowing_date_shift_moves_the_calendar_by_the_same_amount():
    late = (0.25 + 0.5 * np.exp(-((t - 19) ** 2) / (2 * 3.5 ** 2)))[None, :]    # sown 3 windows later
    _, _, a = Ph.detect_stages(wheat, ALL); _, _, b = Ph.detect_stages(late, ALL)
    assert abs((int(b["peak"][0]) - int(a["peak"][0])) - 3) <= 1


def check_saved_stages(stages_npz):
    z = np.load(stages_npz); st = z["stage"]
    for s in st:
        act = [int(x) for x in s if x not in (Ph.OFF, Ph.UNKNOWN)]
        assert act == sorted(act), "stage went backwards inside a season"
    assert set(np.unique(st)) <= {-1, 0, 1, 2, 3, 4}


def run(script, proj, *extra):
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / script), "--root", str(proj), *extra], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-2500:]
    return r.stdout


@pytest.fixture(scope="module")
def proj(tmp_path_factory):
    p = tmp_path_factory.mktemp("p5")
    shutil.copytree(ROOT / "configs", p / "configs")
    tx = (p / "configs/project.yaml").read_text()
    (p / "configs/project.yaml").write_text(re.sub(r"trials: 3000", "trials: 300", re.sub(r"block_km: 10", "block_km: 2.5", tx)))
    synth.make(p / "data/raw/agrifieldnet")
    for s in ["01_build_fields.py", "02_audit_labels.py", "03_select_aoi.py"]: run(s, p)
    from _common import load_meta
    cfg = load_config(p); meta, _ = load_meta(p, cfg); fake_gee.write_fake(p, cfg, meta, season_windows(cfg))
    for s in ["13_assemble_cube.py", "16_clean_cube.py", "17_make_splits.py"]: run(s, p)
    return p


def test_script_runs_and_recovers_the_planted_calendars(proj):
    run("30_growth_stages.py", proj)
    check_saved_stages(proj / "data/processed/stages.npz")
    rep = (proj / "reports/phase5_stages.md").read_text()
    for needle in ["Calendar per surveyed crop", "Plausibility checks", "Cross-check with radar", "Wheat calendar by region", "Median stage durations"]:
        assert needle in rep, needle
    cal = pd.read_parquet(proj / "data/processed/stage_calendar.parquet"); meta = pd.read_parquet(proj / "data/processed/field_meta.parquet")
    names = ["Wheat", "Fallow", "Mustard", "Maize", "Pulses", "Sugarcane", "Other"]
    import json; names = json.load(open(proj / "data/processed/cube_manifest.json"))["classes"]
    m = cal.merge(meta[["field_id", "class_idx", "split"]], on="field_id")
    w = m[(m.class_idx == names.index("Wheat")) & (m.kind == Ph.CYCLE) & m.reliable]
    assert len(w) > 50 and 14 <= w.peak_win.median() <= 18                  # planted wheat peak: window 16
    mu = m[(m.class_idx == names.index("Mustard")) & (m.kind == Ph.CYCLE) & m.reliable]
    assert mu.peak_win.median() < w.peak_win.median()                        # planted mustard peak (12) is earlier
    assert (m[m.class_idx == names.index("Fallow")].kind == Ph.BARE).mean() > 0.9
    row = [l for l in rep.split("Cross-check with radar")[1].splitlines() if l.startswith("| Wheat |")][0].split("|")
    assert float(row[3]) > 0.2 and float(row[5]) > 0.2, row            # planted radar tracks NDVI, so a working check must see agreement
    assert "PASS: Wheat: median peak date" in rep and "PASS: Mustard: median peak date" in rep and "PASS: Sugarcane" in rep
    assert (proj / "reports/figures/phase5_stage_share.png").exists() and (proj / "reports/figures/phase5_examples.png").exists()


def test_real_stages_file_is_well_formed_if_present():
    real = Path(os.environ.get("CROPWATER_ROOT", ROOT)) / "data/processed/stages.npz"
    if not real.exists(): pytest.skip("run scripts/30_growth_stages.py first")
    check_saved_stages(real)
    cal = pd.read_parquet(real.with_name("stage_calendar.parquet"))
    assert cal.reliable.mean() > 0.5, "fewer than half of the fields have a reliable calendar"
