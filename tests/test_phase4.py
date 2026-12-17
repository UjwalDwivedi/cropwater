import re, shutil, subprocess, sys
from pathlib import Path
import numpy as np, pandas as pd, pytest, torch
sys.path.insert(0, str(Path(__file__).parent)); sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import synth, fake_gee
from cropwater.config import load_config, season_windows
from cropwater import seqmodels as S, calibration as C

ROOT = Path(__file__).resolve().parents[1]
CFG = dict(epochs=25, batch_size=64, lr=0.003, weight_decay=0.01, label_smoothing=0.0, noise=0.01, shift=1, tdrop=0.0, moddrop=0.25,
           ssl_epochs=15, ssl_mask=0.3, ssl_lr=0.003, tcn={"channels": 16, "kernel": 3, "dropout": 0.1, "fc": 32},
           transformer={"d_model": 16, "heads": 2, "layers": 1, "ff": 32, "dropout": 0.1})
OPT, SAR = [0, 1, 2], [3, 4]


def toy(n=300, T=25, seed=0):
    rng = np.random.default_rng(seed); y = rng.integers(0, 3, n)
    X = rng.normal(0, 0.3, (n, T, 5)).astype(np.float32)
    X[:, :, :3] += (y[:, None, None] - 1) * 1.5            # classes differ in the OPTICAL channels only
    return X, np.ones((n, T, 2), np.float32), y


def run(script, proj, *extra):
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / script), "--root", str(proj), *extra], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-2500:]
    return r.stdout


def test_model_output_shapes():
    x, o = torch.randn(4, 25, 5), torch.ones(4, 25, 2)
    for arch in ["tcn", "fusion", "transformer"]:
        assert S.build(arch, 5, 25, 3, OPT, SAR, CFG)(x, o).shape == (4, 3)


def test_augmentation_keeps_shapes_and_modality_dropout_hides_values_and_flags():
    x, o = torch.ones(512, 25, 5), torch.ones(512, 25, 2)
    cfg = dict(CFG, noise=0.0, shift=2, tdrop=0.1)
    x2, o2 = S.augment(x.clone(), o.clone(), cfg, torch.tensor(OPT), torch.tensor(SAR), moddrop=0.5)
    assert x2.shape == x.shape and o2.shape == o.shape
    gone = o2[:, :, 0].sum(1) == 0                                    # optical fully hidden samples
    assert gone.any() and (x2[gone][:, :, OPT] == 0).all()           # values hidden together with their flags
    assert (x2[~gone][:, :, SAR] != 0).any()


def test_deep_model_learns_and_depends_on_optical_when_trained_without_dropout():
    X, O, y = toy(); Xv, Ov, yv = toy(200, seed=1)
    p, p_no = S.fit_predict_seq("tcn", X, O, y, Xv, Ov, 3, dict(CFG, moddrop=0), OPT, SAR, seed=0, device="cpu")
    assert (p.argmax(1) == yv).mean() > 0.9
    assert (p_no.argmax(1) == yv).mean() < 0.6                         # optical removed -> no signal left -> brittle, as expected


def test_ssl_pretraining_reduces_reconstruction_loss():
    X, O, _ = toy(400)
    model = S.build("transformer", 5, 25, 3, OPT, SAR, CFG)
    losses = S.pretrain_ssl(model, X, O, CFG, OPT, "cpu", seed=0)
    assert losses[-1] < 0.6 * losses[0]


def test_temperature_scaling_fixes_overconfidence():
    rng = np.random.default_rng(0); n, K = 4000, 4
    y = rng.integers(0, K, n); logits = rng.normal(0, 1, (n, K)); logits[np.arange(n), y] += 1.0
    p = np.exp(3 * logits); p /= p.sum(1, keepdims=True)              # overconfident
    t = C.fit_temperature(p, y)
    q = C._temp(p, t)
    assert t > 1.5 and C.nll(q, y) < C.nll(p, y) and C.ece(q, y) < C.ece(p, y)
    assert C.ece(np.eye(K)[y], y) == 0.0


@pytest.fixture(scope="module")
def proj(tmp_path_factory):
    p = tmp_path_factory.mktemp("p4")
    shutil.copytree(ROOT / "configs", p / "configs")
    t = (p / "configs/project.yaml").read_text()
    (p / "configs/project.yaml").write_text(re.sub(r"trials: 3000", "trials: 300", re.sub(r"block_km: 10", "block_km: 2.5", t)))
    synth.make(p / "data/raw/agrifieldnet")
    for s in ["01_build_fields.py", "02_audit_labels.py", "03_select_aoi.py"]: run(s, p)
    from _common import load_meta
    cfg = load_config(p); meta, _ = load_meta(p, cfg); fake_gee.write_fake(p, cfg, meta, season_windows(cfg))
    for s in ["13_assemble_cube.py", "16_clean_cube.py", "17_make_splits.py"]: run(s, p)
    run("20_run_baselines.py", p, "--fast", "--only", "XGB fused,LSTM fused (interp)")
    run("21_train_deep.py", p, "--fast", "--device", "cpu")
    return p


def test_training_script_saves_valid_oof_for_every_variant(proj):
    sp = pd.read_parquet(proj / "splits/splits_v1.parquet"); pool = (sp.role == "pool").to_numpy()
    for stem in ["TempCNN", "TempCNN_moddrop", "Fusion_moddrop", "Transformer", "Transformer_SSL", "Fusion_moddrop_optical_removed"]:
        z = np.load(proj / f"data/processed/oof_{stem}.npz")
        assert np.allclose(z["proba"][pool].sum(1), 1, atol=1e-4) and np.isnan(z["proba"][~pool]).all(), stem


def test_comparison_report_has_ensembles_ci_calibration(proj):
    run("22_compare_and_calibrate.py", proj, "--include-fast", "--boot", "40")
    rep = (proj / "reports/phase4_summary.md").read_text()
    for needle in ["ENS top3 all", "clearly_different", "Robustness", "ECE before", "Abstention", "Fusion_moddrop", "region prior"]:
        assert needle in rep, needle
    assert (proj / "reports/figures/phase4_models.png").exists()


def test_drop_early_flag_runs_and_names_files(proj):
    run("21_train_deep.py", proj, "--fast", "--device", "cpu", "--only", "TempCNN moddrop", "--drop-early", "5")
    assert (proj / "data/processed/oof_TempCNN_moddrop_drop5early.npz").exists()
