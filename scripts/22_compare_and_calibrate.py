"""Phase 4 verdict: every model + ensembles on one table, paired block-bootstrap against a reference model,
robustness with optical removed, calibration and abstention. Uses saved out-of-fold probabilities only."""
import argparse, glob
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.metrics import confusion_matrix, f1_score
from _common import load_config
from cropwater.data import load_dataset
from cropwater.splits import train_idx
from cropwater.evaluation import summarize, per_class_f1, region_prior_oof
from cropwater.calibration import ece, nll, crossfit_temperature, selective_table
from cropwater.audit import md_table

ap = argparse.ArgumentParser(); ap.add_argument("--root", default=".")
ap.add_argument("--ref", default="XGB_fused", help="reference model (file stem after oof_)")
ap.add_argument("--boot", type=int, default=300); ap.add_argument("--include-fast", action="store_true")
a = ap.parse_args()
d = load_dataset(a.root); cfg = d["cfg"]; sp, man = d["splits"], d["manifest"]
names = man["classes"]; K = len(names); y = sp.class_idx.to_numpy(); region = sp.region_id.to_numpy()
pool = np.where(sp.role == "pool")[0]; yp = y[pool]; fold = sp.fold.to_numpy()[pool]
proc = Path(a.root) / cfg["paths"]["processed"]; rep = Path(a.root) / cfg["paths"]["reports"]; (rep / "figures").mkdir(parents=True, exist_ok=True)

models, skipped = {}, []
for f in sorted(glob.glob(str(proc / "oof_*.npz"))):
    z = np.load(f); nm = Path(f).stem[4:]
    if "fast" in z.files and bool(z["fast"]) and not a.include_fast: skipped.append(f"{nm} (fast-mode file; use --include-fast)"); continue
    if not np.array_equal(z["field_id"], sp.field_id.to_numpy()): skipped.append(f"{nm} (made with different fields/splits)"); continue
    p = z["proba"]
    if np.isfinite(p[pool]).all(): models[nm] = p
    else: skipped.append(f"{nm} (missing predictions for some pool fields: rerun that model)")
if a.ref not in models: raise SystemExit(f"reference {a.ref} not usable. Available: {sorted(models)}. Skipped: {skipped}")
robust = {k: v for k, v in models.items() if k.endswith("optical_removed")}
main = {k: v for k, v in models.items() if k not in robust}
deep = [k for k in main if not k.startswith(("RF_", "XGB_", "LSTM_"))]
top = lambda ks, n: sorted(ks, key=lambda k: -summarize(yp, main[k][pool].argmax(1))["macro_F1"])[:n]
ens = {}
if "LSTM_fused_interp" in main: ens["ENS XGB+LSTM"] = [a.ref, "LSTM_fused_interp"]
if len(deep) >= 2: ens["ENS top3 deep"] = top(deep, 3)
ens["ENS top3 all"] = top(list(main), 3)
for nm, members in ens.items(): main[nm] = np.mean([main[m] for m in members], 0)

folds = [(train_idx(sp, k, cfg["splits"]["buffer_km"]), np.where((sp.role == "pool") & (sp.fold == k))[0]) for k in range(cfg["splits"]["n_folds"])]
rp = region_prior_oof(y, region, folds)
sup = [names.index(c) for c in ["Wheat", "Fallow", "Mustard", "Maize", "Sugarcane"] if c in names]   # classes with enough fields to score
mf = lambda pred, w=None, labels=None: f1_score(yp, pred, labels=labels if labels is not None else sorted(set(yp)), average="macro", sample_weight=w, zero_division=0)

blocks = pd.factorize(sp.block_id.to_numpy()[pool])[0]; nb = blocks.max() + 1; rng = np.random.default_rng(0)
W = [np.bincount(rng.integers(0, nb, nb), minlength=nb)[blocks] for _ in range(a.boot)]   # block bootstrap weights shared by all models
preds = {k: v[pool].argmax(1) for k, v in main.items()}
ref_all = [mf(preds[a.ref], w) for w in W]; ref_sup = [mf(preds[a.ref], w, sup) for w in W]
rows = {"region prior": summarize(yp, rp[pool]) | {"macroF1_5cls": mf(rp[pool], None, sup)}}
for k, pr in preds.items():
    s = summarize(yp, pr); da = np.array([mf(pr, w) for w in W]) - ref_all; ds = np.array([mf(pr, w, sup) for w in W]) - ref_sup
    fstd = np.std([summarize(y[va], main[k][va].argmax(1))["macro_F1"] for _, va in folds])
    rows[k] = s | {"macroF1_5cls": mf(pr, None, sup), "fold_std": fstd, "d_vs_ref": s["macro_F1"] - rows.get(a.ref, s)["macro_F1"] if a.ref in rows else 0.0,
                   "ci_lo": np.percentile(da, 2.5), "ci_hi": np.percentile(da, 97.5), "ci5_lo": np.percentile(ds, 2.5), "ci5_hi": np.percentile(ds, 97.5)}
refm = rows[a.ref]["macro_F1"]
for k in rows:
    if k != "region prior": rows[k]["d_vs_ref"] = rows[k]["macro_F1"] - refm
tab = pd.DataFrame(rows).T.sort_values("macro_F1", ascending=False); tab.index.name = "model"
tab["clearly_different"] = [("yes" if (r.ci_lo > 0 or r.ci_hi < 0) else "no") if k not in (a.ref, "region prior") else "-" for k, r in tab.iterrows()]

best = tab.index[~tab.index.isin(["region prior"])][0]; pb = main[best][pool]
cal, temps = crossfit_temperature(pb, yp, fold)
sel = pd.DataFrame(selective_table(cal, yp)).set_index("min_confidence")
rob = pd.DataFrame({k: {"macro_F1_with_optical": summarize(yp, main[k[:-len('_optical_removed')]][pool].argmax(1))["macro_F1"] if k[:-len('_optical_removed')] in main else np.nan,
                        "macro_F1_optical_removed": summarize(yp, v[pool].argmax(1))["macro_F1"]} for k, v in robust.items()}).T
rob["drop"] = rob.macro_F1_with_optical - rob.macro_F1_optical_removed; rob.index.name = "model"
pc = pd.DataFrame({best: per_class_f1(yp, preds[best], K), a.ref: per_class_f1(yp, preds[a.ref], K), "region prior": per_class_f1(yp, rp[pool], K)}, index=names)
pc.insert(0, "n_fields", np.bincount(yp, minlength=K)); pc.index.name = "class"

cm = confusion_matrix(yp, preds[best], labels=range(K)); cmn = cm / cm.sum(1, keepdims=True)
fig, ax = plt.subplots(figsize=(6.5, 5.5)); im = ax.imshow(cmn, vmin=0, vmax=1, cmap="Blues")
ax.set_xticks(range(K)); ax.set_xticklabels(names, rotation=45, ha="right"); ax.set_yticks(range(K)); ax.set_yticklabels(names)
for i in range(K):
    for j in range(K): ax.text(j, i, f"{cmn[i, j]:.2f}", ha="center", va="center", fontsize=7, color="white" if cmn[i, j] > .5 else "black")
ax.set_title(f"{best}: confusion (CV)"); fig.colorbar(im); fig.tight_layout(); fig.savefig(rep / "figures/phase4_confusion.png", dpi=130); plt.close(fig)
t = tab.sort_values("macro_F1"); fig, ax = plt.subplots(figsize=(8, 0.33 * len(t) + 1.5))
ax.barh(t.index, t.macro_F1, color=["#999" if i == "region prior" else ("#e90" if i.startswith("ENS") else "#3b7") for i in t.index])
ax.set_xlabel("macro-F1 (spatial CV)"); fig.tight_layout(); fig.savefig(rep / "figures/phase4_models.png", dpi=130); plt.close(fig)

txt = f"""# Phase 4 summary: spatial CV on the pool ({len(pool)} fields), test sets untouched

Reference model: {a.ref}. d_vs_ref = macro-F1 difference; the 95% interval comes from a paired block bootstrap
({a.boot} resamples of 10 km blocks), so "clearly_different = no" means the gap is within noise.
macroF1_5cls scores only Wheat, Fallow, Mustard, Maize and Sugarcane (the classes with enough fields to score reliably).
Ensembles pick their members by CV score, so their numbers are slightly optimistic.

## All models
{md_table(tab[['accuracy','balanced_acc','macro_F1','macroF1_5cls','fold_std','d_vs_ref','ci_lo','ci_hi','clearly_different']], '{:.3f}')}

## Per-class F1
{md_table(pc, '{:.3f}')}

## Robustness: optical removed at inference (cloud/fog stress test)
{md_table(rob, '{:.3f}') if len(rob) else 'no deep models run yet'}

## Calibration of {best} (temperature fitted on the other folds)
ECE before {ece(pb, yp):.3f} -> after {ece(cal, yp):.3f};  NLL before {nll(pb, yp):.3f} -> after {nll(cal, yp):.3f};  temperatures {temps}

## Abstention: predictions below a confidence are flagged "uncertain"
{md_table(sel, '{:.3f}')}

{'Skipped (fast-mode or stale files): ' + ', '.join(skipped) if skipped else ''}
Figures: figures/phase4_models.png, figures/phase4_confusion.png
"""
(rep / "phase4_summary.md").write_text(txt); print(txt)
