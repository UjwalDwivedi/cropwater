"""Phase 4: TempCNN, optical/SAR fusion and Transformer (+ self-supervised pretraining) with the same
5-fold spatial CV as Phase 3. Test sets are never touched. Saves out-of-fold probabilities per model."""
import argparse, copy, re, time, warnings
from pathlib import Path
import numpy as np, pandas as pd
import torch
from _common import load_config
from cropwater.data import load_dataset, fit_normalizer, normalize
from cropwater.splits import train_idx
from cropwater.seqmodels import fit_predict_seq
from cropwater.evaluation import summarize
from cropwater.audit import md_table

warnings.filterwarnings("ignore")
ap = argparse.ArgumentParser(); ap.add_argument("--root", default=".")
ap.add_argument("--fast", action="store_true"); ap.add_argument("--only", default="", help="substrings of variant names")
ap.add_argument("--device", default="auto", choices=["auto", "cuda", "cpu"])
ap.add_argument("--drop-early", type=int, default=0, help="hide the first N windows (tests reliance on pre-season signal)")
a = ap.parse_args()
dev = ("cuda" if torch.cuda.is_available() else "cpu") if a.device == "auto" else a.device
if dev == "cuda" and not torch.cuda.is_available(): raise SystemExit("--device cuda requested but PyTorch cannot see a GPU")
print(f"device: {dev}" + (f" ({torch.cuda.get_device_name(0)})" if dev == "cuda" else ""))

d = load_dataset(a.root); cfg = d["cfg"]; D = copy.deepcopy(cfg["deep"])
if a.fast: D.update(epochs=3, ssl_epochs=2, seeds=D["seeds"][:2])
X, Mk, sp, man = d["X"], d["M"], d["splits"], d["manifest"]
names, ch = man["classes"], man["channels"]; K = len(names)
sel = D["channels"]; SAR = {"VV_db", "VH_db", "VH_minus_VV_db"}
opt_idx = [i for i, c in enumerate(sel) if c not in SAR]; sar_idx = [i for i, c in enumerate(sel) if c in SAR]
A = X[:, :, [ch.index(c) for c in sel]].astype(np.float32).copy(); O = Mk.astype(np.float32).copy()
if a.drop_early: A[:, :a.drop_early] = np.nan; O[:, :a.drop_early] = 0.0
y = sp.class_idx.to_numpy(); pool = np.where(sp.role == "pool")[0]
nf, buf = cfg["splits"]["n_folds"], cfg["splits"]["buffer_km"]
folds = [(train_idx(sp, k, buf), np.where((sp.role == "pool") & (sp.fold == k))[0]) for k in range(nf)]
assert set(np.concatenate([np.r_[t, v] for t, v in folds])) <= set(pool), "non-pool field entered CV"
proc = Path(a.root) / cfg["paths"]["processed"]; rep = Path(a.root) / cfg["paths"]["reports"]; rep.mkdir(exist_ok=True)
slug = lambda s: re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_")
suffix = f" drop{a.drop_early}early" if a.drop_early else ""

variants = {"TempCNN": dict(arch="tcn"), "TempCNN moddrop": dict(arch="tcn", moddrop=D["moddrop"]),
            "Fusion moddrop": dict(arch="fusion", moddrop=D["moddrop"]),
            "Transformer": dict(arch="transformer"), "Transformer SSL": dict(arch="transformer", ssl=True)}
want = [s.strip().lower() for s in a.only.split(",") if s.strip()]
rows = {}
for name, v in variants.items():
    if want and not any(w in name.lower() for w in want): continue
    t0 = time.time(); P = P2 = None
    for k, (tr, va) in enumerate(folds):
        An = normalize(A, fit_normalizer(A, tr))
        kw = {}
        if v.get("ssl"):   # label-free pretraining data: unlabelled fields + this fold's TRAINING fields (never its validation fields)
            rs = np.where(sp.use_for_ssl.to_numpy() & ~((sp.role == "pool") & (sp.fold == k)).to_numpy())[0]
            kw = dict(ssl=True, Xssl=An[rs], Ossl=O[rs])
        res = [fit_predict_seq(v["arch"], An[tr], O[tr], y[tr], An[va], O[va], K, D, opt_idx, sar_idx, seed=s, device=dev,
                               moddrop=v.get("moddrop", 0.0), **kw) for s in D["seeds"]]
        if P is None: P, P2 = (np.full((len(D["seeds"]), len(sp), K), np.nan, np.float32) for _ in range(2))
        P[:, va] = np.stack([r[0] for r in res]); P2[:, va] = np.stack([r[1] for r in res])
    full = name + suffix
    for nm, arr in [(full, P), (full + " optical removed", P2)]:
        np.savez_compressed(proc / f"oof_{slug(nm)}.npz", proba_seeds=arr, proba=arr.mean(0), field_id=sp.field_id.to_numpy(), fast=np.bool_(a.fast))
    s1, s2 = summarize(y[pool], P.mean(0)[pool].argmax(1)), summarize(y[pool], P2.mean(0)[pool].argmax(1))
    sstd = np.std([summarize(y[pool], P[s][pool].argmax(1))["macro_F1"] for s in range(len(P))]) if len(P) > 1 else np.nan
    rows[full] = {"accuracy": s1["accuracy"], "macro_F1": s1["macro_F1"], "seed_std": sstd,
                  "macro_F1_optical_removed": s2["macro_F1"], "drop_when_optical_removed": s1["macro_F1"] - s2["macro_F1"], "minutes": (time.time() - t0) / 60}
    print(f"  {full:28s} macro-F1 {s1['macro_F1']:.3f}  (optical removed {s2['macro_F1']:.3f})  {rows[full]['minutes']:.1f} min", flush=True)

tab = pd.DataFrame(rows).T.sort_values("macro_F1", ascending=False); tab.index.name = "model"
txt = ("# Phase 4 deep models: 5-fold spatial CV on the pool\n\n" + ("**FAST MODE: numbers are meaningless**\n\n" if a.fast else "")
       + md_table(tab, "{:.3f}") + "\n\nRun scripts/22_compare_and_calibrate.py for the full comparison with Phase 3, ensembles and significance tests.\n")
(rep / f"phase4_deep{'_fast' if a.fast else ''}{'_' + suffix.strip().replace(' ', '_') if suffix else ''}.md").write_text(txt); print("\n" + txt)
