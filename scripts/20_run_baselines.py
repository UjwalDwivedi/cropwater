"""Phase 3: baseline ladder (majority, region prior, Random Forest, XGBoost, LSTM) with 5-fold SPATIAL CV
on the pool only. The frozen test sets (test_spatial, test_region) are never touched here."""
import argparse, copy, json, time, warnings
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.impute import SimpleImputer
from sklearn.metrics import confusion_matrix
from _common import load_config
from cropwater.data import load_dataset, fit_normalizer, normalize
from cropwater.splits import train_idx
from cropwater.features import build_features, seq_inputs
from cropwater.models import fit_predict_rf, fit_predict_xgb, fit_predict_lstm
from cropwater.evaluation import summarize, per_class_f1, region_prior_oof
from cropwater.audit import md_table

warnings.filterwarnings("ignore")
ap = argparse.ArgumentParser(); ap.add_argument("--root", default=".")
ap.add_argument("--fast", action="store_true", help="tiny models: smoke test only, numbers are meaningless")
ap.add_argument("--device", default="auto", choices=["auto", "cpu", "cuda"], help="device for the LSTM (RF and XGBoost always use the CPU)")
ap.add_argument("--only", default="", help="comma-separated substrings of model names, e.g. RF,LSTM")
a = ap.parse_args()
import torch
if a.device == "cuda" and not torch.cuda.is_available():
    raise SystemExit("--device cuda was requested but PyTorch cannot see a GPU (torch.cuda.is_available() is False)")
dev = ("cuda" if torch.cuda.is_available() else "cpu") if a.device == "auto" else a.device
print(f"LSTM device: {dev}" + (f" ({torch.cuda.get_device_name(0)})" if dev == "cuda" else ""), flush=True)
d = load_dataset(a.root); cfg = d["cfg"]; Mc = copy.deepcopy(cfg["models"])
if a.fast:
    Mc["rf"]["n_estimators"] = 40; Mc["xgb"]["n_estimators"] = 30
    Mc["lstm"].update(epochs=3, hidden=16); Mc["seeds"] = Mc["seeds"][:2]
X, Mk, sp, man = d["X"], d["M"], d["splits"], d["manifest"]
names, ch = man["classes"], man["channels"]; K = len(names)
y, region = sp.class_idx.to_numpy(), sp.region_id.to_numpy()
pool = np.where(sp.role == "pool")[0]; nf, buf = cfg["splits"]["n_folds"], cfg["splits"]["buffer_km"]
folds = [(train_idx(sp, k, buf), np.where((sp.role == "pool") & (sp.fold == k))[0]) for k in range(nf)]
used = np.unique(np.concatenate([np.r_[tr, va] for tr, va in folds]))
assert set(used) <= set(pool), "a non-pool (test/unlabelled) field entered CV"
proc = Path(a.root) / cfg["paths"]["processed"]; rep = Path(a.root) / cfg["paths"]["reports"]
(rep / "figures").mkdir(parents=True, exist_ok=True)
want = [s.strip().lower() for s in a.only.split(",") if s.strip()]
sel = lambda name: not want or any(w in name.lower() for w in want)

results, importances, timing = {}, {}, {}

def slug(name): return name.replace(" ", "_").replace("(", "").replace(")", "")

def run(name, fn):
    f = proc / f"oof_{slug(name)}.npz"
    if not sel(name):                       # --only given: reuse an earlier result for the other models
        if want and f.exists():
            z = np.load(f)
            if "proba_seeds" in z.files and "fast" in z.files and np.array_equal(z["field_id"], sp.field_id.to_numpy()) and bool(z["fast"]) == a.fast:
                results[name] = z["proba_seeds"]
                if "importance" in z.files: importances[name] = [z["importance"]]
                print(f"  {name:28s} (reused from earlier run)")
        return
    t0 = time.time(); oof = None
    for tr, va in folds:
        P = fn(tr, va)
        if oof is None: oof = np.full((P.shape[0], len(sp), K), np.nan, np.float32)
        oof[:, va, :] = P
    results[name] = oof; timing[name] = time.time() - t0
    extra = {"importance": np.mean(importances[name], 0)} if name in importances else {}
    np.savez_compressed(f, proba_seeds=oof, proba=oof.mean(0), field_id=sp.field_id.to_numpy(), fast=np.bool_(a.fast), **extra)
    print(f"  {name:28s} macro-F1 {summarize(y[pool], oof.mean(0)[pool].argmax(1))['macro_F1']:.3f}   ({timing[name]:.0f}s)", flush=True)

# ---- tabular models on hand-crafted features
F = build_features(X, ch)
print("features:", {k: v.shape[1] for k, v in F.items()})
bad = [c for c in F["fused"].columns if any(c.lower().startswith(p) for p in ("lat", "lon", "wx", "mask", "area", "region"))]
assert not bad, f"region-identifying features present: {bad}"
def tab(kind, fs):
    arr = F[fs].to_numpy(np.float32)
    def fn(tr, va):
        imp = SimpleImputer(strategy="median", keep_empty_features=True).fit(arr[tr])
        f = fit_predict_rf if kind == "RF" else fit_predict_xgb
        p, fi = f(imp.transform(arr[tr]), y[tr], imp.transform(arr[va]), K, Mc["rf" if kind == "RF" else "xgb"])
        importances.setdefault(f"{kind} {fs}", []).append(fi)
        return p[None]
    return fn
print("Random Forest / XGBoost")
for kind in ["RF", "XGB"]:
    for fs in ["optical", "sar", "fused"]:
        run(f"{kind} {fs}", tab(kind, fs))

def xgb_fair(fs, weighting):
    """Fair comparison with the deep models: sqrt class weights and the same seeds, probabilities averaged."""
    arr = F[fs].to_numpy(np.float32)
    def fn(tr, va):
        imp = SimpleImputer(strategy="median", keep_empty_features=True).fit(arr[tr]); a_tr, a_va = imp.transform(arr[tr]), imp.transform(arr[va])
        return np.stack([fit_predict_xgb(a_tr, y[tr], a_va, K, Mc["xgb"], seed=s, device=dev, weighting=weighting)[0] for s in Mc["seeds"]])
    return fn
run("XGB fused sqrt3", xgb_fair("fused", "sqrt"))

# ---- LSTM (interpolated gaps vs masked gaps = the missing-data shortcut experiment)
print("LSTM")
def lstm(mode):
    A, M2 = seq_inputs(X, Mk, ch, Mc["lstm"]["channels"], mode)
    def fn(tr, va):
        An = normalize(A, fit_normalizer(A, tr))
        if M2 is not None: An = np.concatenate([An, M2], axis=2)
        return np.stack([fit_predict_lstm(An[tr], y[tr], An[va], K, Mc["lstm"], seed=s, device=dev) for s in Mc["seeds"]])
    return fn
run("LSTM fused (interp)", lstm("interp"))
run("LSTM fused (masked)", lstm("masked"))

# ---- baselines computed exactly like the models (training folds only)
gm = np.full(len(sp), -1)
for tr, va in folds: gm[va] = np.bincount(y[tr]).argmax()
rp = region_prior_oof(y, region, folds)
yp = y[pool]

rows = {"majority class": summarize(yp, gm[pool]) | {"fold_std": np.nan, "seed_std": np.nan},
        "region prior": summarize(yp, rp[pool]) | {"fold_std": np.nan, "seed_std": np.nan}}
ens = {}
for name, o in results.items():
    e = o.mean(0); ens[name] = e; pred = e.argmax(1)
    fstd = np.std([summarize(y[va], pred[va])["macro_F1"] for _, va in folds])
    sstd = np.std([summarize(yp, o[s][pool].argmax(1))["macro_F1"] for s in range(len(o))]) if len(o) > 1 else np.nan
    rows[name] = summarize(yp, pred[pool]) | {"fold_std": fstd, "seed_std": sstd}
tab1 = pd.DataFrame(rows).T.sort_values("macro_F1", ascending=False); tab1.index.name = "model"
tab1["vs_region_prior"] = tab1.macro_F1 - rows["region prior"]["macro_F1"]
best = tab1.index[~tab1.index.isin(["majority class", "region prior"])][0] if len(ens) else None

out = [f"# Phase 3 baselines: 5-fold spatial CV on the pool ({len(pool)} labelled fields)\n",
       f"Test sets untouched. Buffer {buf} km, blocks {cfg['splits']['block_km']} km. " + ("**FAST MODE: numbers are meaningless**\n" if a.fast else ""),
       "macro-F1 is the headline metric (classes are imbalanced). fold_std = spread over the 5 folds; seed_std = spread over LSTM seeds.\n",
       "## All models\n" + md_table(tab1, "{:.3f}")]
if best:
    pc = pd.DataFrame({m: per_class_f1(yp, ens[m][pool].argmax(1), K) for m in list(tab1.index[~tab1.index.isin(['majority class'])][:4]) if m in ens} |
                      {"region prior": per_class_f1(yp, rp[pool], K)}, index=names)
    cnt = np.bincount(yp, minlength=K); pc.insert(0, "n_fields", cnt); pc.index.name = "class"
    out.append("## Per-class F1 (top models + region prior)\n" + md_table(pc, "{:.3f}"))
    pr = []
    for r in np.unique(region[pool]):
        m = region[pool] == r
        pr.append({"region": int(r), "n": int(m.sum()), "best_acc": summarize(yp[m], ens[best][pool][m].argmax(1))["accuracy"],
                   "best_macroF1": summarize(yp[m], ens[best][pool][m].argmax(1))["macro_F1"],
                   "prior_acc": summarize(yp[m], rp[pool][m])["accuracy"], "prior_macroF1": summarize(yp[m], rp[pool][m])["macro_F1"]})
    out.append(f"## Per region: best model ({best}) vs region prior\n" + md_table(pd.DataFrame(pr).set_index("region"), "{:.3f}"))
    abl = pd.DataFrame({k: {fs: rows[f"{k} {fs}"]["macro_F1"] for fs in ["optical", "sar", "fused"] if f"{k} {fs}" in rows} for k in ["RF", "XGB"]}).T
    abl.index.name = "model"; out.append("## Ablation: which sensor carries the signal (macro-F1)\n" + md_table(abl, "{:.3f}"))
    if "LSTM fused (interp)" in rows and "LSTM fused (masked)" in rows:
        dlt = rows["LSTM fused (masked)"]["macro_F1"] - rows["LSTM fused (interp)"]["macro_F1"]
        out.append(f"## Missing-data shortcut check (LSTM)\nmasked minus interpolated macro-F1 = {dlt:+.3f}. "
                   "A clearly positive gap means the model profits from WHICH windows are missing (a region fingerprint), not from crop signal.\n")
    for key in [k for k in importances if k.endswith("fused")]:
        imp = pd.Series(np.mean(importances[key], 0), index=F["fused"].columns).sort_values(ascending=False).head(12)
        out.append(f"## Top features: {key}\n" + md_table(imp.to_frame("importance"), "{:.4f}"))
    cm = confusion_matrix(yp, ens[best][pool].argmax(1), labels=range(K)); cmn = cm / cm.sum(1, keepdims=True)
    fig, ax = plt.subplots(figsize=(6.5, 5.5)); im = ax.imshow(cmn, vmin=0, vmax=1, cmap="Blues")
    ax.set_xticks(range(K)); ax.set_xticklabels(names, rotation=45, ha="right"); ax.set_yticks(range(K)); ax.set_yticklabels(names)
    for i in range(K):
        for j in range(K): ax.text(j, i, f"{cmn[i, j]:.2f}", ha="center", va="center", fontsize=7, color="white" if cmn[i, j] > .5 else "black")
    ax.set_title(f"{best}: row-normalised confusion (CV)"); fig.colorbar(im); fig.tight_layout()
    fig.savefig(rep / "figures/phase3_confusion.png", dpi=130); plt.close(fig)
    fig, ax = plt.subplots(figsize=(8, 0.35 * len(tab1) + 1.5)); t = tab1.sort_values("macro_F1")
    ax.barh(t.index, t.macro_F1, xerr=t.fold_std.fillna(0), color=["#999" if i in ("majority class", "region prior") else "#3b7" for i in t.index])
    ax.set_xlabel("macro-F1 (CV, error bar = fold std)"); fig.tight_layout(); fig.savefig(rep / "figures/phase3_models.png", dpi=130); plt.close(fig)
out.append("Figures: figures/phase3_models.png, figures/phase3_confusion.png\n")
(rep / "phase3_baselines.md").write_text("\n".join(out)); print("\n" + "\n".join(out))
