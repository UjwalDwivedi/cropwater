import json, shutil, subprocess, sys
from pathlib import Path
import geopandas as gpd, pytest
sys.path.insert(0, str(Path(__file__).parent))
import synth

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def proj(tmp_path_factory):
    p = tmp_path_factory.mktemp("proj")
    shutil.copytree(ROOT / "configs", p / "configs")
    synth.make(p / "data/raw/agrifieldnet")
    return p


def run(script, proj, *extra):
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / script), "--root", str(proj), *extra],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout


def test_end_to_end(proj):
    run("01_build_fields.py", proj)
    f = gpd.read_parquet(proj / "data/interim/fields.parquet")
    assert (f.split == "train").sum() > 2000 and (f.split == "test").sum() > 300
    assert f.usable.mean() > 0.95                       # 28 px fields survive a 5 m buffer
    assert (f[f.split == "test"].crop_id == -1).all()   # test labels hidden
    assert abs(f.area_m2.median() - 280 * 280) < 1500   # polygonization preserves area

    run("02_audit_labels.py", proj)
    cm = json.loads((proj / "data/interim/class_map.json").read_text())
    assert "Wheat" in cm["classes"] and "Pulses" in cm["classes"] or "Other" in cm["classes"]
    fa = gpd.read_parquet(proj / "data/interim/fields_audited.parquet")
    assert fa.region_id.nunique() >= 3                  # three well-separated synthetic regions

    run("03_select_aoi.py", proj)
    aoi = gpd.read_file(proj / "data/interim/aoi.geojson")
    assert len(aoi) == 1 and aoi.n_fields.iloc[0] >= 300


def test_command_zone_logic():
    from shapely.geometry import LineString, box
    from cropwater.command import canals_from_overpass, canal_distance_zones
    js = {"elements": [{"type": "way", "tags": {"waterway": "canal"},
                        "geometry": [{"lat": 26.5, "lon": 82.0}, {"lat": 26.5, "lon": 82.2}]}]}
    c = canals_from_overpass(js)
    z = canal_distance_zones(c, box(81.95, 26.4, 82.25, 26.6))
    assert len(z) == 4 and z.geometry.area.min() >= 0
