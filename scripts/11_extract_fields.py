"""Pull per-field, per-window Sentinel-1/2 statistics from Earth Engine. Resumable: re-run to continue."""
import argparse, sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import pandas as pd
from tqdm import tqdm
from _common import load_config, load_meta
from cropwater.config import season_windows
from cropwater.gee import init_ee, window_image, extract_fields, with_retries
from cropwater.processing import make_batches, chunk_path, check_manifest

ap = argparse.ArgumentParser()
ap.add_argument("--root", default="."); ap.add_argument("--project", default=None)
ap.add_argument("--dry-run", action="store_true", help="40 fields x 2 mid-season windows, separate folder, prints a sanity table")
a = ap.parse_args()
cfg = load_config(a.root); G = cfg["gee"]
meta, buf = load_meta(a.root, cfg)
wins = season_windows(cfg)
batches = make_batches(meta, G["batch_size"])
raw = Path(a.root) / cfg["paths"]["interim"] / ("gee_raw_dryrun" if a.dry_run else "gee_raw")
if a.dry_run:
    batches = [batches[0][:40]]; todo_w = [10, 11]
    import shutil; shutil.rmtree(raw, ignore_errors=True)
else:
    todo_w = list(range(len(wins)))
check_manifest(raw, {"season": [str(wins[0][0]), str(wins[-1][1])], "window_days": cfg["season"]["window_days"],
                     "batch_size": G["batch_size"], "n_fields": int(len(meta)), "s1_pad_days": G["s1_pad_days"],
                     "s2_max_cloudy_pct": G["s2_max_cloudy_pct"], "dry_run": a.dry_run})
geo = buf.set_index("field_id")
ee = init_ee(a.project or G["project"])
tasks = [(wi, bi) for wi in todo_w for bi in range(len(batches)) if not chunk_path(raw, wi, bi).exists()]
print(f"{len(meta)} fields, {len(batches)} batches, {len(todo_w)} windows -> {len(tasks)} requests left")


def run(task):
    wi, bi = task
    s, e = wins[wi]
    img = window_image(ee, s.isoformat(), e.isoformat(), cfg)
    d = extract_fields(ee, geo.loc[batches[bi]].reset_index(), img, G["scale_m"])
    d["window"] = wi
    tmp = chunk_path(raw, wi, bi).with_suffix(".tmp")
    d.to_parquet(tmp); tmp.rename(chunk_path(raw, wi, bi))
    return task

fails = []
with ThreadPoolExecutor(G["workers"]) as ex:
    futs = {ex.submit(run, t): t for t in tasks}
    for f in tqdm(as_completed(futs), total=len(futs)):
        try: f.result()
        except Exception as e:
            fails.append((futs[f], repr(e)[:200]))
if fails:
    print(f"\n{len(fails)} requests failed (re-run the same command to retry them). First errors:")
    for t, e in fails[:5]: print(" ", t, e)
    sys.exit(1)
if a.dry_run:
    d = pd.concat(pd.read_parquet(p) for p in sorted(raw.glob("w*.parquet")))
    show = [c for c in ["window", "NDVI_mean", "NDWI_mean", "B8_mean", "VV_lin_mean", "VH_lin_mean", "s2_valid_mean", "s1_valid_mean"] if c in d]
    print("\nDRY RUN looks like this (NDVI should be 0-1, valid fractions 0-1):")
    print(d.groupby("window")[show[1:]].describe().T.round(3).loc[lambda t: t.index.get_level_values(1).isin(["count", "mean", "min", "max"])].to_string())
print("done ->", raw)
