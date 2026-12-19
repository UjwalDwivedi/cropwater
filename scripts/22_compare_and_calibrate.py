"""Phase 4 verdict from saved out-of-fold probabilities: all models and ensembles on one table, paired block-bootstrap
tests (all classes AND the five well-supported classes), per-region and per-class views, robustness, calibration, abstention."""
import argparse, glob, re
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.metrics import confusion_matrix
from _common import load_config
from cropwater.data import load_dataset
from cropwater.splits import train_idx
from cropwater.evaluation import summarize, per_class_f1, region_prior_oof, weighted_macro_f1
from cropwater.calibration import ece, nll, crossfit_temperature
from cropwater.audit import md_table

ap = argparse.ArgumentParser(); ap.add_argument("--root", default=".")
ap.add_argument("--ref", default=None, help="reference model (stem after oof_). Default: XGB_fused_sqrt3 if present (fair comparison), else XGB_fused")
ap.add_argument("--boot", type=int, default=2000); ap.add_argument("--include-fast", action="store_true")
a = ap.parse_args()
d = load_dataset(a.root); cfg = d["cfg"]; sp, man = d["splits"], d["manifest"]
names = man["classes"]; K = len(names); y = sp.class_idx.to_numpy(); region = sp.region_id.to_numpy()
pool = np.where(sp.role == "pool")[0]; yp = y[pool]; fold = sp.fold.to_numpy()[pool]; rp_pool = region[pool]
proc = Path(a.root) / cfg["paths"]["processed"]; rep = Path(a.root) / cfg["paths"]["reports"]; (rep / "figures").mkdir(parents=True, exist_ok=True)

models, skipped = {}, []
for f in sorted(glob.glob(str(proc / "oof_*.npz"))):
    z = np.load(f); nm = Path(f).stem[4:]
    if "fast" in z.files and bool(z["fast"]) and not a.include_fast: skipped.append(f"{nm} (fast-mode file; use --include-fast)"); continue
    if not np.array_equal(z["field_id"], sp.field_id.to_numpy()): skipped.append(f"{nm} (made with different fields/splits)"); continue
    if np.isfinite(z["proba"][pool]).all(): models[nm] = z["proba"]
    else: skipped.append(f"{nm} (missing predictions for some pool fields: rerun that model)")
ref = a.ref or ("XGB_fused_sqrt3" if "XGB_fused_sqrt3" in models else "XGB_fused")
if ref not in models: raise SystemExit(f"reference {ref} not usable. Available: {sorted(models)}. Skipped: {skipped}")

ABL = re.compile(r"drop\d+early")
robust = {k: v for k, v in models.items() if k.endswith("optical_removed")}
main = {k: v for k, v in models.items() if k not in robust}
ablation = [k for k in main if ABL.search(k)]
cands = [k for k in main if k not in ablation]                    # ablation runs never become ensemble members
deep = [k for k in cands if not k.startswith(("RF_", "XGB_", "LSTM_"))]
macro = lambda k: summarize(yp, main[k][pool].argmax(1))["macro_F1"]
ens = {}
fixed = [m for m in ["TempCNN", "TempCNN_moddrop", "Fusion_moddrop"] if m in main]
if len(fixed) == 3: ens["ENS fixed3"] = fixed                      # chosen in advance, not by CV score: no selection optimism
if "LSTM_fused_interp" in main: ens["ENS ref+LSTM"] = [ref, "LSTM_fused_interp"]
if len(deep) >= 3:
    t3 = sorted(deep, key=lambda k: -macro(k))[:3]
    if set(t3) != set(fixed): ens["ENS top3 deep (CV-selected)"] = t3
for nm, members in ens.items(): main[nm] = np.mean([main[m] for m in members], 0)

folds = [(train_idx(sp, k, cfg["splits"]["buffer_km"]), np.where((sp.role == "pool") & (sp.fold == k))[0]) for k in range(cfg["splits"]["n_folds"])]
rprior = region_prior_oof(y, region, folds)[pool]
present = sorted(set(yp)); sup = [names.index(c) for c in ["Wheat", "Fallow", "Mustard", "Maize", "Sugarcane"] if c in names]
blocks = pd.factorize(sp.block_id.to_numpy()[pool])[0]; nb = blocks.max() + 1; rng = np.random.default_rng(0)
W = np.stack([np.bincount(rng.integers(0, nb, nb), minlength=nb)[blocks] for _ in range(a.boot)]).astype(float)   # one set of block resamples shared by all models
ones = np.ones(len(yp))
preds = {k: v[pool].argmax(1) for k, v in main.items()}
boot = lambda pr, labels: np.array([weighted_macro_f1(yp, pr, w, K, labels) for w in W])
ref_all, ref_sup = boot(preds[ref], present), boot(preds[ref], sup)
ci = lambda x: (np.percentile(x, 2.5), np.percentile(x, 97.5))
rows = {"region prior": summarize(yp, rprior) | {"macroF1_5cls": weighted_macro_f1(yp, rprior, ones, K, sup), "kind": "baseline"}}
for k, pr in preds.items():
    s = summarize(yp, pr); da, ds = boot(pr, present) - ref_all, boot(pr, sup) - ref_sup
    rows[k] = s | {"macroF1_5cls": weighted_macro_f1(yp, pr, ones, K, sup), "kind": "ensemble" if k in ens else ("ablation" if k in ablation else "model"),
                   "fold_std": np.std([summarize(y[va], main[k][va].argmax(1))["macro_F1"] for _, va in folds]),
                   "d_vs_ref": s["macro_F1"] - summarize(yp, preds[ref])["macro_F1"], "ci_lo": ci(da)[0], "ci_hi": ci(da)[1],
                   "d5": weighted_macro_f1(yp, pr, ones, K, sup) - weighted_macro_f1(yp, preds[ref], ones, K, sup), "ci5_lo": ci(ds)[0], "ci5_hi": ci(ds)[1]}
tab = pd.DataFrame(rows).T; tab.index.name = "model"
sig = lambda lo, hi: "yes" if (lo > 0 or hi < 0) else "no"
for col, (lo, hi) in {"clearly_different": ("ci_lo", "ci_hi"), "clearly_different_5cls": ("ci5_lo", "ci5_hi")}.items():
    tab[col] = [sig(r[lo], r[hi]) if k not in (ref, "region prior") else "-" for k, r in tab.iterrows()]
tab = tab.sort_values("macro_F1", ascending=False)

best = [k for k in tab.index if k not in ("region prior",) and tab.loc[k, "kind"] != "ablation"][0]; pb = main[best][pool]
cal, temps = crossfit_temperature(pb, yp, fold); use = cal if ece(cal, yp) < ece(pb, yp) else pb
conf, predb = use.max(1), use.argmax(1)

# per-region view: macro-F1 over the classes that exist in that region
regs = sorted(set(rp_pool)); reg_rows = {}
for k in ["region prior"] + [k for k in tab.index if k != "region prior" and tab.loc[k, "kind"] != "ablation"]:
    pr = rprior if k == "region prior" else preds[k]
    reg_rows[k] = {f"F1 r{r} (n={int((rp_pool == r).sum())})": summarize(yp[rp_pool == r], pr[rp_pool == r])["macro_F1"] for r in regs} | \
                  {f"acc r{r}": summarize(yp[rp_pool == r], pr[rp_pool == r])["accuracy"] for r in regs}
regtab = pd.DataFrame(reg_rows).T; regtab.index.name = "model"

# abstention per true class: how much of each class is kept, and how right the kept part is
ab = []
for c, nm in enumerate(names):
    m = yp == c; r = {"class": nm, "n": int(m.sum())}
    for tau in (0.5, 0.7, 0.9):
        kept = m & (conf >= tau); r[f"kept@{tau}"] = kept.sum() / max(m.sum(), 1); r[f"recall_kept@{tau}"] = (predb[kept] == c).mean() if kept.any() else np.nan
    r["share_of_flagged@0.7"] = ((m & (conf < 0.7)).sum()) / max((conf < 0.7).sum(), 1); ab.append(r)
ab = pd.DataFrame(ab).set_index("class")
tot = {t: {"coverage": float((conf >= t).mean()), "accuracy_on_kept": float((predb[conf >= t] == yp[conf >= t]).mean())} for t in (0.5, 0.7, 0.8, 0.9)}
SUF = "_optical_removed"
rob = pd.DataFrame({k: {"macro_F1_with_optical": summarize(yp, main[k[:-len(SUF)]][pool].argmax(1))["macro_F1"] if k[:-len(SUF)] in main else np.nan,
                        "macro_F1_optical_removed": summarize(yp, v[pool].argmax(1))["macro_F1"]} for k, v in robust.items()}).T
rob["drop"] = rob.macro_F1_with_optical - rob.macro_F1_optical_removed; rob.index.name = "model"
pc = pd.DataFrame({best: per_class_f1(yp, preds[best], K), ref: per_class_f1(yp, preds[ref], K), "region prior": per_class_f1(yp, rprior, K)}, index=names)
pc.insert(0, "n_fields", np.bincount(yp, minlength=K)); pc.index.name = "class"

cm = confusion_matrix(yp, preds[best], labels=range(K)); cmn = cm / cm.sum(1, keepdims=True)
fig, ax = plt.subplots(figsize=(6.5, 5.5)); im = ax.imshow(cmn, vmin=0, vmax=1, cmap="Blues")
ax.set_xticks(range(K)); ax.set_xticklabels(names, rotation=45, ha="right"); ax.set_yticks(range(K)); ax.set_yticklabels(names)
for i in range(K):
    for j in range(K): ax.text(j, i, f"{cmn[i, j]:.2f}", ha="center", va="center", fontsize=7, color="white" if cmn[i, j] > .5 else "black")
ax.set_title(f"{best}: confusion (CV)"); fig.colorbar(im); fig.tight_layout(); fig.savefig(rep / "figures/phase4_confusion.png", dpi=130); plt.close(fig)
t = tab.sort_values("macro_F1"); fig, ax = plt.subplots(figsize=(8, 0.33 * len(t) + 1.5))
ax.barh(t.index, t.macro_F1, color=["#999" if i == "region prior" else ("#e90" if i.startswith("ENS") else ("#bbb" if i in ablation else "#3b7")) for i in t.index])
ax.set_xlabel("macro-F1 (spatial CV)"); fig.tight_layout(); fig.savefig(rep / "figures/phase4_models.png", dpi=130); plt.close(fig)

show = ["kind", "accuracy", "balanced_acc", "macro_F1", "macroF1_5cls", "fold_std", "d_vs_ref", "ci_lo", "ci_hi", "clearly_different", "d5", "ci5_lo", "ci5_hi", "clearly_different_5cls"]
txt = f"""# Phase 4 summary: spatial CV on the pool ({len(pool)} fields), test sets untouched

Reference model: **{ref}**{' (seed-averaged, same sqrt class weights as the deep models)' if ref == 'XGB_fused_sqrt3' else ' (single seed, balanced weights: NOT a like-for-like comparison with the deep models; run 20_run_baselines.py --only sqrt3)'}.
Intervals are 95% from a paired block bootstrap ({a.boot} resamples of 10 km blocks); "clearly_different = no" means the gap is within noise.
`d_vs_ref`/`ci` use all classes; `d5`/`ci5` use only Wheat, Fallow, Mustard, Maize and Sugarcane (the classes with enough fields to score reliably): **judge model quality on the 5-class columns**.
Ablation runs are listed but never used as ensemble members. `ENS fixed3` was chosen in advance (no selection by score); CV-selected ensembles are slightly optimistic.

## All models
{md_table(tab[show], '{:.3f}')}

Ensemble members: {'; '.join(f"{k}: {', '.join(v)}" for k, v in ens.items())}

## Per region (macro-F1 over the classes present in that region; the region prior is the bar)
{md_table(regtab, '{:.3f}')}

## Per-class F1
{md_table(pc, '{:.3f}')}

## Robustness: optical removed at inference (cloud/fog stress test)
{md_table(rob, '{:.3f}') if len(rob) else 'no deep models run yet'}

## Calibration of {best}
ECE raw {ece(pb, yp):.3f} vs temperature-scaled {ece(cal, yp):.3f} (NLL {nll(pb, yp):.3f} vs {nll(cal, yp):.3f}); abstention below uses the {'scaled' if use is cal else 'raw'} probabilities.

## Abstention (predictions under a confidence threshold are flagged "uncertain")
Overall: {'; '.join(f'conf>={t}: keeps {v["coverage"]:.0%} at {v["accuracy_on_kept"]:.1%} accuracy' for t, v in tot.items())}.
These overall figures are dominated by Wheat and Fallow and are NOT comparable to the problem statement's 85% accuracy target (a different quantity). Per class:
{md_table(ab, '{:.3f}')}

{'Skipped: ' + ', '.join(skipped) if skipped else ''}
Figures: figures/phase4_models.png, figures/phase4_confusion.png
"""
(rep / "phase4_summary.md").write_text(txt); print(txt)
