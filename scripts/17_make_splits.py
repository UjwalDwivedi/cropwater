"""Phase 2: build and FREEZE the train/CV/test splits, and record the baselines every model must beat."""
import argparse, json
from pathlib import Path
import numpy as np, pandas as pd
from sklearn.metrics import accuracy_score, f1_score
from _common import load_config
from cropwater.splits import make_splits, file_sha256
from cropwater.audit import md_table

ap = argparse.ArgumentParser(); ap.add_argument("--root", default=".")
ap.add_argument("--force", action="store_true", help="overwrite a frozen split (do not do this after seeing test results)")
a = ap.parse_args()
cfg = load_config(a.root); S = cfg["splits"]
root = Path(a.root); proc = root / cfg["paths"]["processed"]; rep = root / cfg["paths"]["reports"]
out_dir = root / "splits"; out_dir.mkdir(exist_ok=True)
f_par, f_sha = out_dir / f"splits_{S['version']}.parquet", out_dir / f"splits_{S['version']}.sha256"
if f_par.exists() and not a.force:
    raise SystemExit(f"{f_par} already exists and is frozen. Use it, or bump splits.version in the config.")

meta = pd.read_parquet(proc / "field_meta.parquet")
names = json.load(open(proc / "cube_manifest.json"))["classes"]
sp = make_splits(meta, len(names), S)
sp.to_parquet(f_par); f_sha.write_text(file_sha256(f_par) + "\n")

lab = sp[sp.class_idx >= 0].assign(cls=lambda d: d.class_idx.map(lambda i: names[i]))
role_tab = pd.crosstab(lab.cls, lab.role)[[r for r in ["pool", "test_spatial", "test_region", "buffer_dropped"] if r in lab.role.unique()]]
fold_tab = pd.crosstab(lab[lab.role == "pool"].cls, lab[lab.role == "pool"].fold)
reg_tab = pd.crosstab(lab.region_id, lab.role)

# baselines the models must beat (computed from POOL labels only)
pool = sp[sp.role == "pool"]; maj = int(pool.class_idx.mode().iloc[0])
def evaluate(test, pred): return accuracy_score(test.class_idx, pred), f1_score(test.class_idx, pred, average="macro")
ts, tr = sp[sp.role == "test_spatial"], sp[sp.role == "test_region"]
prior = pool.groupby("region_id").class_idx.agg(lambda s: s.mode().iloc[0])
b = {"global majority on test_spatial": evaluate(ts, np.full(len(ts), maj)),
     "region prior on test_spatial": evaluate(ts, ts.region_id.map(prior).fillna(maj).astype(int)),
     "global majority on test_region": evaluate(tr, np.full(len(tr), maj))}
btab = pd.DataFrame(b, index=["accuracy", "macro_F1"]).T
sizes = sp.role.value_counts()
txt = f"""# Phase 2 splits ({S['version']}, FROZEN)

Test region held out entirely: region {int(sp[sp.role == 'test_region'].region_id.iloc[0]) if len(tr) else 'n/a'} ({len(tr)} labelled fields)
Blocks: {S['block_km']} km. Buffer: {S['buffer_km']} km. Folds: {S['n_folds']}. Seed {S['seed']}.

## Fields per role
{sizes.to_string()}

## Labelled fields per class and role
{md_table(role_tab)}

## Pool fields per class and CV fold
{md_table(fold_tab)}

## Labelled fields per region and role
{md_table(reg_tab)}

## Baselines to beat (from pool labels only)
{md_table(btab, '{:.3f}')}

Any model that does not beat the region-prior row is not learning crops.
Classes with fewer than 30 test fields have noisy scores: check the table before quoting them.
"""
(rep / "phase2_splits.md").write_text(txt); print(txt)
print("sha256:", f_sha.read_text().strip())
