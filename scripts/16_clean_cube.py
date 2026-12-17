"""Mask fog/cloud-contaminated optical field-windows. Writes field_cube_clean.npz; raw cube is untouched."""
import argparse, json, datetime as dt
from pathlib import Path
import numpy as np, pandas as pd
from _common import load_config
from cropwater.cleaning import clean_cube, cell_ids, FLAG_LOW, FLAG_DIP, FLAG_EXTREME

ap = argparse.ArgumentParser(); ap.add_argument("--root", default=".")
a = ap.parse_args()
cfg = load_config(a.root); C = cfg["cleaning"]
proc = Path(a.root) / cfg["paths"]["processed"]; rep = Path(a.root) / cfg["paths"]["reports"]
z = np.load(proc / "field_cube.npz"); man = json.load(open(proc / "cube_manifest.json"))
meta = pd.read_parquet(proc / "field_meta.parquet")
X2, M2, flags, st = clean_cube(z["X"], z["M"], meta, man["channels"], C["cell_deg"], C["min_obs_per_cell"],
                               C["abs_floor_ndvi"], C["dip_margin"], C["extreme_ndvi"])
np.savez_compressed(proc / "field_cube_clean.npz", X=X2, V=z["V"], M=M2, W=z["W"], field_id=z["field_id"], flags=flags)

starts = [dt.date.fromisoformat(w[0]) for w in man["windows"]]
bad = flags > 0
rows = []
cells = cell_ids(meta, C["cell_deg"])
for c in np.unique(cells[bad.any(1)]):
    for t in np.where(bad[cells == c].any(0))[0]:
        n = int((bad[cells == c][:, t]).sum())
        r = meta.region_id[cells == c].mode().iloc[0]
        kinds = int(np.bitwise_or.reduce(flags[cells == c][:, t]))
        rows.append((int(r), int(c), starts[t].isoformat(), n, ("low " if kinds & FLAG_LOW else "") + ("dip " if kinds & FLAG_DIP else "") + ("extreme" if kinds & FLAG_EXTREME else "")))
tab = pd.DataFrame(rows, columns=["region", "cell", "window_start", "fields_masked", "rule"]).sort_values("fields_masked", ascending=False)
share = 1 - st["s2_observed_after"] / st["s2_observed_before"]
txt = f"""# Cube cleaning

S2 field-windows observed: {st['s2_observed_before']} -> {st['s2_observed_after']} ({share:.2%} masked)
Rule hits (a field-window can hit several): implausibly low {st['flag_low']}, dip below both neighbours {st['flag_dip']}, extreme |NDVI| {st['flag_extreme']}
Share of observations that could be judged (cell-window had >= {C['min_obs_per_cell']} observed fields): {st['tested_share']:.1%}

## Largest masked cell-windows
{tab.head(15).to_string(index=False)}
"""
(rep / "phase1_cleaning.md").write_text(txt); print(txt)
