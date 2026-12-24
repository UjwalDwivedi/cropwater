import os, re, shutil, subprocess, sys
from pathlib import Path
import numpy as np, pandas as pd, pytest
sys.path.insert(0, str(Path(__file__).parent)); sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import synth, fake_gee
from cropwater.config import load_config, season_windows
from cropwater import irrigation as I
from cropwater.modis import best_composite, to_eight_day_mm
import datetime as dt

ROOT = Path(__file__).resolve().parents[1]
EFF = dict(min_window_mm=5.0, fraction=0.8)


def stage_row(T=22):  # 3 initial, 4 development, 8 mid, 5 late, rest off
    return np.array([[1] * 3 + [2] * 4 + [3] * 8 + [4] * 5 + [0] * (T - 20)])


def balance(stage, et0_val=30.0, rain_val=0.0, **kw):
    N, T = stage.shape; kc, g = I.kc_from_stage(stage, 0.3, 1.15, 0.3)
    args = dict(awc=np.full(N, 140.0), zr=np.tile([0.3, 1.0], (N, 1)), p=np.full(N, 0.55), eff_rain=EFF); args.update(kw)
    return I.run_balance(kc, g, np.isfinite(kc), np.full((N, T), et0_val), np.full((N, T), rain_val), **args), kc


def test_effective_rain_ignores_small_showers_and_takes_a_fraction_of_big_ones():
    pe = I.effective_rain(np.array([0, 3, 4.9, 5, 50, np.nan]), 5.0, 0.8)
    assert pe.tolist() == [0, 0, 0, 4.0, 40.0, 0]


def test_kc_curve_ramps_between_the_stage_values_and_is_nan_off_season():
    kc, g = I.kc_from_stage(stage_row(), 0.3, 1.15, 0.3); k = kc[0]
    assert np.allclose(k[:3], 0.3) and np.allclose(k[7:15], 1.15) and np.isnan(k[20:]).all()
    assert np.all(np.diff(k[2:8]) > 0) and 0.3 < k[3] < 1.15            # development ramps up
    assert np.all(np.diff(k[14:20]) < 0) and 0.3 < k[16] < 1.15          # late season ramps down
    assert g[0, 0] == 0 and g[0, 10] == 1 and 0 < g[0, 4] < 1


def test_ndvi_kc_follows_greenness_and_is_clipped():
    k = I.kc_from_ndvi(np.array([0.05, 0.3, 0.6, 0.95]), 1.64, 0.14, 0.3, 1.25)
    assert k[0] == 0.3 and k[-1] == 1.25 and np.all(np.diff(k) >= 0)


def test_water_balance_closes_exactly():
    r, _ = balance(stage_row(), rain_val=12.0)
    d = r["dr_end"] - r["dr_start"]; rhs = -r["pe"] + r["eta"] + r["dp"] - r["irr_net"]
    ok = np.isfinite(d); assert np.allclose(d[ok], rhs[ok], atol=1e-4)
    assert (r["eta"][ok] <= r["etc"][ok] + 1e-5).all()


def test_dry_weather_triggers_periodic_irrigation_and_status_cycles_through_soon_to_urgent():
    r, _ = balance(stage_row()); s = r["status"][0]
    assert (r["irr_net"][0] > 0).sum() >= 2 and I.URGENT in s and I.SOON in s and I.NONE in s
    assert (s[20:] == I.NOCROP).all()
    due = r["irr_net"][0] > 0; assert (s[due] == I.URGENT).all()            # irrigation is applied exactly in urgent windows


def test_heavy_rain_replaces_irrigation_and_excess_percolates():
    dry, _ = balance(stage_row()); wet, _ = balance(stage_row(), rain_val=60.0)
    assert np.nansum(wet["irr_net"]) < np.nansum(dry["irr_net"]) and np.nansum(wet["dp"]) > 0


def test_no_irrigation_scenario_stresses_the_crop_and_cuts_actual_et():
    irr, _ = balance(stage_row()); no, _ = balance(stage_row(), irrigate=False)
    assert np.nansum(no["irr_net"]) == 0 and np.nansum(no["eta"]) < np.nansum(irr["eta"]) and np.nanmax(no["ratio"]) >= 1


def test_etc_scales_exactly_with_et0_and_kc():
    a, _ = balance(stage_row()); b, _ = balance(stage_row(), et0_val=33.0)
    assert np.isclose(np.nansum(b["etc"]) / np.nansum(a["etc"]), 1.1)


def test_larger_soil_store_means_fewer_irrigations():
    small, _ = balance(stage_row(), awc=np.full(1, 90.0)); big, _ = balance(stage_row(), awc=np.full(1, 190.0))
    assert (big["irr_net"] > 0).sum() <= (small["irr_net"] > 0).sum()


def test_shifting_harvest_earlier_removes_the_last_late_window():
    s = stage_row(); s2 = I.shift_harvest_earlier(s, 1)
    assert (s2 == I.LATE).sum() == (s == I.LATE).sum() - 1 and s2[0, 19] == I.OFF


def test_modis_composite_matching_and_short_year_end_scaling():
    assert best_composite(dt.date(2021, 10, 15), dt.date(2021, 10, 23))[:2] == (dt.date(2021, 10, 16), 8)
    s, n, ov = best_composite(dt.date(2021, 12, 25), dt.date(2022, 1, 2)); assert n in (5, 6, 8) and ov > 0
    assert np.isclose(to_eight_day_mm(np.array([100.0]), 5)[0], 10.0 * 8 / 5) and np.isnan(to_eight_day_mm(np.array([32767.0]), 8)[0])


def run(script, proj, *extra):
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / script), "--root", str(proj), *extra], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-2500:]
    return r.stdout


@pytest.fixture(scope="module")
def proj(tmp_path_factory):
    p = tmp_path_factory.mktemp("p7"); shutil.copytree(ROOT / "configs", p / "configs")
    tx = (p / "configs/project.yaml").read_text()
    (p / "configs/project.yaml").write_text(re.sub(r"boot: 300", "boot: 40", re.sub(r"trials: 3000", "trials: 300", re.sub(r"block_km: 10", "block_km: 2.5", tx))))
    synth.make(p / "data/raw/agrifieldnet")
    for s in ["01_build_fields.py", "02_audit_labels.py", "03_select_aoi.py"]: run(s, p)
    from _common import load_meta
    cfg = load_config(p); meta, _ = load_meta(p, cfg); fake_gee.write_fake(p, cfg, meta, season_windows(cfg))
    for s in ["13_assemble_cube.py", "16_clean_cube.py", "17_make_splits.py", "30_growth_stages.py"]: run(s, p)
    return p


def check_outputs(base):
    z = np.load(base / "irrigation.npz"); st = np.load(base / "stages.npz")
    assert (z["field_id"] == st["field_id"]).all()
    s, etc, irr = z["status"], z["etc"], z["irr_net"]
    assert set(np.unique(s)) <= {-1, 0, 1, 2} and ((s == -1) == ~np.isfinite(etc)).all()
    assert np.nanmin(etc) >= 0 and np.nanmin(irr) >= 0 and (s[np.nan_to_num(irr) > 0] == 2).all()
    long = pd.read_parquet(base / "advisory.parquet"); assert len(long) == int(np.isfinite(etc).sum())
    assert (long.etc_mm >= 0).all() and set(long.status.unique()) <= {0, 1, 2} and long.field_id.isin(z["field_id"]).all()


def test_script_runs_and_outputs_are_consistent(proj):
    run("32_irrigation_advisory.py", proj); check_outputs(proj / "data/processed")
    rep = (proj / "reports/phase7_irrigation.md").read_text()
    for needle in ["What it is not", "Seasonal totals per crop", "Advisory classes", "Check 1", "Sensitivity", "Parameters used", "SIMULATED"]:
        assert needle in rep, needle
    for f in ["examples", "status_by_window", "sensitivity", "zone_demand"]: assert (proj / f"reports/figures/phase7_{f}.png").exists()
    sens = rep.split("**Seasonal ETc**")[1].split("**Seasonal net irrigation**")[0]
    row = [l for l in sens.splitlines() if l.startswith("| Kc +10%")][0].split("|")
    vals = [float(x) for x in row[2:-1] if x.strip() not in ("", "nan")]; assert vals and all(8.0 < v < 12.0 for v in vals), row


def test_real_irrigation_file_is_well_formed_if_present():
    base = Path(os.environ.get("CROPWATER_ROOT", ROOT)) / "data/processed"
    if not (base / "irrigation.npz").exists(): pytest.skip("run scripts/32_irrigation_advisory.py first")
    check_outputs(base)
