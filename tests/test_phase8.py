import os, re, shutil, subprocess, sys
from pathlib import Path
import numpy as np, pandas as pd, pytest
sys.path.insert(0, str(Path(__file__).parent)); sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import synth, fake_gee
from cropwater.config import load_config, season_windows
from cropwater.splits import check_training_rows, file_sha256
from cropwater.evaluation import weighted_accuracy

ROOT = Path(__file__).resolve().parents[1]


def run(script, proj, *extra, ok=True):
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / script), "--root", str(proj), *extra], capture_output=True, text=True)
    if ok: assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-2500:]
    return r


@pytest.fixture(scope="module")
def proj(tmp_path_factory):
    p = tmp_path_factory.mktemp("p8"); shutil.copytree(ROOT / "configs", p / "configs")
    tx = (p / "configs/project.yaml").read_text()
    (p / "configs/project.yaml").write_text(re.sub(r"trials: 3000", "trials: 300", re.sub(r"block_km: 10", "block_km: 2.5", tx)))
    synth.make(p / "data/raw/agrifieldnet")
    for s in ["01_build_fields.py", "02_audit_labels.py", "03_select_aoi.py"]: run(s, p)
    from _common import load_meta
    cfg = load_config(p); meta, _ = load_meta(p, cfg); fake_gee.write_fake(p, cfg, meta, season_windows(cfg))
    for s in ["13_assemble_cube.py", "16_clean_cube.py", "17_make_splits.py"]: run(s, p)
    run("40_final_evaluation.py", p, "--fast", "--device", "cpu")
    return p


def test_training_guard_rejects_any_non_pool_field(proj):
    sp = pd.read_parquet(proj / "splits/splits_v1.parquet")
    pool = np.where(sp.role == "pool")[0]; check_training_rows(sp, pool)                       # fine
    for bad_role in ["test_spatial", "test_region", "unlabelled_ssl"]:
        row = np.where(sp.role == bad_role)[0][:1]
        with pytest.raises(RuntimeError): check_training_rows(sp, np.r_[pool[:5], row])


def test_second_scoring_of_the_test_sets_is_refused_unless_forced(proj):
    assert (proj / "reports/test_touch_log_fast.md").exists()
    r = run("40_final_evaluation.py", proj, "--fast", "--device", "cpu", ok=False)
    assert r.returncode != 0 and "already scored" in (r.stdout + r.stderr)
    log = (proj / "reports/test_touch_log_fast.md").read_text()
    assert file_sha256(proj / "splits/splits_v1.parquet") in log and "pre-registered config" in log
    assert run("40_final_evaluation.py", proj, "--fast", "--device", "cpu", "--force").returncode == 0


def test_predictions_cover_every_field_and_are_valid(proj):
    out = pd.read_parquet(proj / "data/processed/final_predictions_fast.parquet"); sp = pd.read_parquet(proj / "splits/splits_v1.parquet")
    names = __import__("json").load(open(proj / "data/processed/cube_manifest.json"))["classes"]
    assert len(out) == len(sp) and (out.field_id.to_numpy() == sp.field_id.to_numpy()).all()
    probs = out[[f"p_{n}" for n in names]].to_numpy()
    assert np.allclose(probs.sum(1), 1, atol=1e-4) and out.confidence.between(1 / len(names) - 1e-6, 1.0).all()
    assert (out.pred_name.to_numpy() == np.array(names)[probs.argmax(1)]).all()
    assert (out.in_training.to_numpy() == (sp.role == "pool").to_numpy()).all()                  # test fields are flagged as held-out


def test_report_contains_both_test_sets_with_intervals_and_caveats(proj):
    rep = (proj / "reports/phase8_final_fast.md").read_text()
    for needle in ["Test set 1", "Test set 2", "FINAL ensemble", "region prior", "XGBoost (fair ref.)", "Paired block-bootstrap", "Per-class F1", "noisy (<30 fields)",
                   "Abstention", "Optical removed at inference", "scored once", "fixed before any test field"]:
        assert needle in rep, needle
    assert re.search(r"\| accuracy \| macro-F1", rep) or "accuracy" in rep
    assert re.search(r"\d\.\d{3} \[\d\.\d{3}, \d\.\d{3}\]", rep)                                 # estimates come with intervals
    assert (proj / "reports/figures/phase8_confusion_fast.png").exists()


def test_weighted_accuracy_helper():
    y = np.array([0, 1, 1, 2]); p = np.array([0, 1, 2, 2])
    assert weighted_accuracy(y, p, np.ones(4)) == 0.75 and weighted_accuracy(y, p, np.array([0, 0, 1, 0])) == 0.0


def test_real_final_outputs_are_consistent_if_present():
    base = Path(os.environ.get("CROPWATER_ROOT", ROOT)); f = base / "data/processed/final_predictions.parquet"
    if not f.exists(): pytest.skip("run scripts/40_final_evaluation.py first")
    out = pd.read_parquet(f); sp = pd.read_parquet(base / "splits/splits_v1.parquet"); log = (base / "reports/test_touch_log.md").read_text()
    assert len(out) == len(sp) and (out.in_training.to_numpy() == (sp.role == "pool").to_numpy()).all()
    assert out.filter(like="p_").sum(1).sub(1).abs().max() < 1e-3 and out.isna().sum().sum() == 0
    assert file_sha256(base / "splits/splits_v1.parquet") in log, "splits changed after the test sets were scored"
