"""Phase 8: train the PRE-REGISTERED ensemble on the whole pool and score it ONCE on the two frozen test sets
(test_spatial: held-out 10 km blocks; test_region: the held-out region). Also predicts a crop for every field (for the map).
A guard file stops a second scoring of the test sets: results must not steer further tuning."""
import argparse, copy, datetime as dt, json, subprocess, warnings
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
import torch
from sklearn.impute import SimpleImputer
from sklearn.metrics import confusion_matrix
from _common import load_config
from cropwater.data import load_dataset, fit_normalizer, normalize
from cropwater.splits import check_training_rows, file_sha256
from cropwater.features import build_features
from cropwater.models import fit_predict_xgb
from cropwater.seqmodels import fit_predict_seq
from cropwater.evaluation import summarize, per_class_f1, weighted_macro_f1, weighted_accuracy
from cropwater.calibration import ece
from cropwater.audit import md_table

warnings.filterwarnings("ignore")
ap = argparse.ArgumentParser(); ap.add_argument("--root", default="."); ap.add_argument("--fast", action="store_true", help="smoke test with tiny models (separate outputs and guard file)")
ap.add_argument("--device", default="auto", choices=["auto", "cuda", "cpu"]); ap.add_argument("--force", action="store_true", help="score the test sets AGAIN (only with a documented reason)")
a = ap.parse_args()
dev = ("cuda" if torch.cuda.is_available() else "cpu") if a.device == "auto" else a.device
d = load_dataset(a.root); cfg = d["cfg"]; Fc = cfg["final"]; D = copy.deepcopy(cfg["deep"])
tag = "_fast" if a.fast else ""
proc = Path(a.root) / cfg["paths"]["processed"]; rep = Path(a.root) / cfg["paths"]["reports"]; (rep / "figures").mkdir(parents=True, exist_ok=True)
log = rep / f"test_touch_log{tag}.md"
if log.exists() and not a.force:
    raise SystemExit(f"{log} exists: the test sets were already scored on the date recorded there (already scored). Re-scoring after seeing results invalidates them. Use --force only with a documented reason.")
seeds, B = (Fc["seeds"][:2], 100) if a.fast else (Fc["seeds"], Fc["boot"])
if a.fast: D.update(epochs=3)
X, Mk, sp, man = d["X"], d["M"], d["splits"], d["manifest"]; names, ch = man["classes"], man["channels"]; K = len(names)
y = sp.class_idx.to_numpy(); role = sp.role.to_numpy(); region = sp.region_id.to_numpy(); N = len(sp)
pool, ts, tr = (np.where(role == r)[0] for r in ["pool", "test_spatial", "test_region"])
check_training_rows(sp, pool)

# ---------- final deep ensemble: trained on the whole pool, predicts every field
sel = D["channels"]; SAR = {"VV_db", "VH_db", "VH_minus_VV_db"}
opt_idx = [i for i, c in enumerate(sel) if c not in SAR]; sar_idx = [i for i, c in enumerate(sel) if c in SAR]
A = X[:, :, [ch.index(c) for c in sel]].astype(np.float32); O = Mk.astype(np.float32)
An = normalize(A, fit_normalizer(A, pool))                          # statistics from pool fields only
V = {"TempCNN": dict(arch="tcn"), "TempCNN moddrop": dict(arch="tcn", moddrop=D["moddrop"]), "Fusion moddrop": dict(arch="fusion", moddrop=D["moddrop"])}
P, P0 = [], []
for nm in Fc["models"]:
    for s in seeds:
        p, p0 = fit_predict_seq(V[nm]["arch"], An[pool], O[pool], y[pool], An, O, K, D, opt_idx, sar_idx, seed=s, device=dev, moddrop=V[nm].get("moddrop", 0.0))
        P.append(p); P0.append(p0)
    print(f"trained {nm} x {len(seeds)} seeds", flush=True)
ens, ens0 = np.mean(P, 0), np.mean(P0, 0)

# ---------- reference models (same pool only)
Fx = build_features(X, ch)["fused"].to_numpy(np.float32)
imp = SimpleImputer(strategy="median", keep_empty_features=True).fit(Fx[pool]); Fi = imp.transform(Fx)
xgb = np.mean([fit_predict_xgb(Fi[pool], y[pool], Fi, K, cfg["models"]["xgb"], seed=s, weighting="sqrt")[0] for s in cfg["models"]["seeds"][:len(seeds)]], 0)
major = int(np.bincount(y[pool]).argmax())
prior_map = pd.Series(y[pool]).groupby(region[pool]).agg(lambda v: np.bincount(v).argmax()).to_dict()
prior_pred = np.array([prior_map.get(r, major) for r in region]); major_pred = np.full(N, major)
preds = {"majority class": major_pred, "region prior": prior_pred, "XGBoost (fair ref.)": xgb.argmax(1), "FINAL ensemble": ens.argmax(1)}

# ---------- evaluation (once)
rng = np.random.default_rng(0); SUP = [names.index(c) for c in ["Wheat", "Fallow", "Mustard", "Maize", "Sugarcane"] if c in names]
ci = lambda v: (np.percentile(v, 2.5), np.percentile(v, 97.5))
def evaluate(idx, title):
    yt = y[idx]; present = sorted(set(yt)); sup = [c for c in SUP if c in present]
    blk = pd.factorize(sp.block_id.to_numpy()[idx])[0]; nb = blk.max() + 1
    Wt = np.stack([np.bincount(rng.integers(0, nb, nb), minlength=nb)[blk] for _ in range(B)]).astype(float); ones = np.ones(len(idx))
    rows, bf = {}, {}
    for k, pr in preds.items():
        p_ = pr[idx]; f_all = np.array([weighted_macro_f1(yt, p_, w, K, present) for w in Wt]); f_sup = np.array([weighted_macro_f1(yt, p_, w, K, sup) for w in Wt])
        acc = np.array([weighted_accuracy(yt, p_, w) for w in Wt]); bf[k] = (f_all, f_sup)
        rows[k] = {"accuracy": f"{weighted_accuracy(yt, p_, ones):.3f} [{ci(acc)[0]:.3f}, {ci(acc)[1]:.3f}]",
                   "macro-F1": f"{weighted_macro_f1(yt, p_, ones, K, present):.3f} [{ci(f_all)[0]:.3f}, {ci(f_all)[1]:.3f}]",
                   "macro-F1 solid classes": f"{weighted_macro_f1(yt, p_, ones, K, sup):.3f} [{ci(f_sup)[0]:.3f}, {ci(f_sup)[1]:.3f}]"}
    t = pd.DataFrame(rows).T; t.index.name = "model"
    diffs = {}
    for ref in ["XGBoost (fair ref.)", "region prior"]:
        da, ds = bf["FINAL ensemble"][0] - bf[ref][0], bf["FINAL ensemble"][1] - bf[ref][1]
        diffs[f"ensemble minus {ref}"] = {"macro-F1": f"{da.mean():+.3f} [{ci(da)[0]:+.3f}, {ci(da)[1]:+.3f}]", "macro-F1 solid classes": f"{ds.mean():+.3f} [{ci(ds)[0]:+.3f}, {ci(ds)[1]:+.3f}]"}
    pc = pd.DataFrame({"support": np.bincount(yt, minlength=K), **{k: per_class_f1(yt, preds[k][idx], K) for k in ["FINAL ensemble", "XGBoost (fair ref.)", "region prior"]}}, index=names)
    pc = pc[pc.support > 0]; pc["note"] = np.where(pc.support < 30, "noisy (<30 fields)", ""); pc.index.name = "class"
    conf, pe = ens[idx].max(1), ens[idx].argmax(1); ab = []
    for c in sorted(present):
        m = yt == c; r = {"class": names[c], "n": int(m.sum())}
        for tau in (0.5, 0.7, 0.9): kept = m & (conf >= tau); r[f"kept@{tau}"] = kept.sum() / m.sum(); r[f"recall_kept@{tau}"] = (pe[kept] == c).mean() if kept.any() else np.nan
        ab.append(r)
    ab = pd.DataFrame(ab).set_index("class")
    ov = {t: (float((conf >= t).mean()), float((pe[conf >= t] == yt[conf >= t]).mean()) if (conf >= t).any() else np.nan) for t in (0.5, 0.7, 0.9)}
    s0 = summarize(yt, ens0[idx].argmax(1)); s1 = summarize(yt, pe)
    cm = confusion_matrix(yt, pe, labels=range(K)); cmn = cm / np.maximum(cm.sum(1, keepdims=True), 1)
    txt = (f"## {title}\n\n" + md_table(t, "{}") + "\n\nPaired block-bootstrap differences (95% interval):\n" + md_table(pd.DataFrame(diffs).T, "{}") +
           "\n\nPer-class F1 (support = fields of that class in this test set):\n" + md_table(pc, "{:.3f}") +
           f"\n\nOptical removed at inference: macro-F1 {s0['macro_F1']:.3f} (with optical {s1['macro_F1']:.3f}). Calibration: ECE {ece(ens[idx], yt):.3f}.\n\n"
           "Abstention (ensemble confidence): " + "; ".join(f"conf>={t}: keeps {v[0]:.0%} at {v[1]:.1%} accuracy" for t, v in ov.items()) + "\n" + md_table(ab, "{:.3f}") + "\n")
    return txt, cmn, bf
txt_ts, cm_ts, _ = evaluate(ts, f"Test set 1: held-out spatial blocks ({len(ts)} fields)")
txt_tr, cm_tr, _ = evaluate(tr, f"Test set 2: held-out region ({len(tr)} fields; classes absent there count as errors if predicted)")

try:
    cv = np.mean([np.load(proc / f"oof_{s}.npz")["proba"] for s in ["TempCNN", "TempCNN_moddrop", "Fusion_moddrop"]], 0)
    cv_txt = f"Phase 4 cross-validation of the same ensemble on the pool: macro-F1 {summarize(y[pool], cv[pool].argmax(1))['macro_F1']:.3f}, accuracy {summarize(y[pool], cv[pool].argmax(1))['accuracy']:.3f}."
except Exception: cv_txt = "Phase 4 cross-validation numbers not found."

fig, axs = plt.subplots(1, 2, figsize=(13, 5.2))
for ax, cmn, ttl in zip(axs, [cm_ts, cm_tr], ["held-out blocks", "held-out region"]):
    im = ax.imshow(cmn, vmin=0, vmax=1, cmap="Blues"); ax.set_xticks(range(K)); ax.set_xticklabels(names, rotation=45, ha="right"); ax.set_yticks(range(K)); ax.set_yticklabels(names); ax.set_title(f"Final ensemble, {ttl}")
    for i in range(K):
        for j in range(K): ax.text(j, i, f"{cmn[i, j]:.2f}", ha="center", va="center", fontsize=6.5, color="white" if cmn[i, j] > .5 else "black")
fig.tight_layout(); fig.savefig(rep / f"figures/phase8_confusion{tag}.png", dpi=130); plt.close(fig)

pred = ens.argmax(1)
out = pd.DataFrame({"field_id": sp.field_id.to_numpy(), "role": role, "region_id": region, "survey_class": y, "pred_class": pred, "pred_name": np.array(names)[pred], "confidence": ens.max(1),
                    "confidence_no_optical": ens0.max(1), "pred_class_no_optical": ens0.argmax(1), "in_training": role == "pool"})
for c, nm in enumerate(names): out[f"p_{nm}"] = ens[:, c]
out.to_parquet(proc / f"final_predictions{tag}.parquet")

sha = file_sha256(Path(a.root) / "splits" / f"splits_{cfg['splits']['version']}.parquet")
try: commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=a.root).stdout.strip() or "unknown"
except Exception: commit = "unknown"
report = f"""# Phase 8: final evaluation on the frozen test sets{' (FAST SMOKE TEST: meaningless numbers)' if a.fast else ''}

**Protocol.** The ensemble below was fixed before any test field was scored (config `final:`): {', '.join(Fc['models'])}, {len(seeds)} seeds each, probabilities averaged, trained on all {len(pool)} pool fields (never on test fields; normalisation statistics also from the pool). 
The comparison model is XGBoost with the same class weighting and seeds. Intervals are 95% from a paired block bootstrap ({B} resamples of 10 km blocks). macro-F1 is taken over the classes that occur in each test set. 
"solid classes" = Wheat, Fallow, Mustard, Maize, Sugarcane (those present). **These test sets are scored once; nothing may be tuned on these numbers.**

{cv_txt}

{txt_ts}
{txt_tr}
Figures: figures/phase8_confusion{tag}.png. Predictions for all {N} fields: data/processed/final_predictions{tag}.parquet (`in_training` marks fields the model was fitted on: their predictions are not held-out).
"""
(rep / f"phase8_final{tag}.md").write_text(report)
log.write_text(f"# Test-set touch log{tag}\n\nScored on {dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')} (git {commit})\n- test_spatial fields: {len(ts)}; test_region fields: {len(tr)}\n"
               f"- models: {Fc['models']}; seeds: {seeds}\n- splits sha256: {sha}\n- pre-registered config: {json.dumps(Fc)}\n\nThe test sets must not be used again for model selection or tuning.\n")
print(report)
