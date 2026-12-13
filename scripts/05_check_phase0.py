"""Step 5: verify Phase 0 exit criteria and write the decision log."""
import argparse, json, sys
from pathlib import Path
import geopandas as gpd
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cropwater.config import load_config, season_windows

ap = argparse.ArgumentParser()
ap.add_argument("--root", default=".")
a = ap.parse_args()
root = Path(a.root); cfg = load_config(root)
interim = root / cfg["paths"]["interim"]; rep = root / cfg["paths"]["reports"]

checks, info = [], {}
def check(name, ok, detail=""):
    checks.append((name, bool(ok), detail)); print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""))

wins = season_windows(cfg)
check("season is a whole number of 8-day windows", len(wins) == 25, f"{len(wins)} windows {wins[0][0]} -> {wins[-1][1]}")
for p in ["fields.parquet", "fields_buffered.parquet", "fields_audited.parquet", "class_map.json", "aoi.geojson", "command_area.geojson"]:
    check(f"artifact exists: {p}", (interim / p).exists())

if (interim / "class_map.json").exists():
    cm = json.loads((interim / "class_map.json").read_text())
    real = [c for c in cm["classes"] if c != "Other"]
    ok = len(real) >= 4 and all(cm["field_counts"][c] >= cm["min_fields_per_class"] for c in real)
    check(">=4 real classes, each >= min fields", ok, str(cm["field_counts"]))
    info["classes"] = cm["field_counts"]
if (interim / "aoi.geojson").exists() and (interim / "fields_audited.parquet").exists():
    aoi = gpd.read_file(interim / "aoi.geojson")
    f = gpd.read_parquet(interim / "fields_audited.parquet")
    lab = f[(f.split == "train") & f.usable & (f.class_idx >= 0)]
    inside = lab[lab.within(aoi.geometry.iloc[0])]
    check(f"AOI has >= {cfg['aoi']['min_labelled_fields']} labelled usable fields", len(inside) >= cfg["aoi"]["min_labelled_fields"], str(len(inside)))
    b = aoi.geometry.iloc[0].bounds
    info["aoi_bounds"] = [round(v, 4) for v in b]; info["aoi_fields"] = len(inside)
if (interim / "command_area.geojson").exists():
    ca = gpd.read_file(interim / "command_area.geojson")
    info["command_source"] = ca["source"].iloc[0] if "source" in ca else "unknown"
    check("command-area layer present", len(ca) > 0, info["command_source"])

ok_all = all(c[1] for c in checks)
log = f"""# Phase 0 decision log

Status: {'ALL EXIT CRITERIA MET' if ok_all else 'INCOMPLETE'}

| Decision | Value |
|---|---|
| Season | {cfg['season']['name']}: {cfg['season']['start']} -> {cfg['season']['end']}, {len(wins)} x {cfg['season']['window_days']}-day windows |
| Classes (usable labelled fields) | {info.get('classes')} |
| Inner buffer | {cfg['labels']['inner_buffer_m']} m |
| Pilot AOI bounds (lon_min, lat_min, lon_max, lat_max) | {info.get('aoi_bounds')} |
| Labelled usable fields in AOI | {info.get('aoi_fields')} |
| Command-area layer | {info.get('command_source')} |

## Checks
""" + "\n".join(f"- {'PASS' if ok else 'FAIL'}: {n} {('(' + d + ')') if d else ''}" for n, ok, d in checks)
(rep / "phase0_decision_log.md").write_text(log)
print("\n" + ("PHASE 0 COMPLETE" if ok_all else "PHASE 0 INCOMPLETE") + f" -> {rep/'phase0_decision_log.md'}")
sys.exit(0 if ok_all else 1)
