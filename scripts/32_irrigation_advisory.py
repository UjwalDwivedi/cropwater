"""Phase 7: crop water demand (FAO-56 ETc), 8-day water deficit and irrigation advisory per field, aggregated by canal zone.
Crop = the survey label during development (so the water balance is judged apart from classifier errors); the deployed
pipeline will use the Phase 4 crop map. Soil water capacity is a regional default (no soil map): see the sensitivity table."""
import argparse, copy, warnings
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.stats import spearmanr
from _common import load_config
from cropwater.config import season_windows
from cropwater.data import load_dataset
from cropwater.phenology import CYCLE, STANDING, BARE, INVALID, STAGE_NAMES
from cropwater import irrigation as I
from cropwater.audit import md_table

warnings.filterwarnings("ignore")
ap = argparse.ArgumentParser(); ap.add_argument("--root", default="."); a = ap.parse_args()
d = load_dataset(a.root); cfg = d["cfg"]; C = cfg["irrigation"]
X, M, W, meta, man = d["X"], d["M"], d["W"], d["meta"], d["manifest"]
ch, names, wxc = man["channels"], man["classes"], man["wx_channels"]; N, T = X.shape[:2]; step = cfg["season"]["window_days"]
proc = Path(a.root) / cfg["paths"]["processed"]; rep = Path(a.root) / cfg["paths"]["reports"]; interim = Path(a.root) / cfg["paths"]["interim"]
(rep / "figures").mkdir(parents=True, exist_ok=True)
stg = np.load(proc / "stages.npz"); cal = pd.read_parquet(proc / "stage_calendar.parquet")
assert (stg["field_id"] == meta.field_id.to_numpy()).all() and (cal.field_id.to_numpy() == meta.field_id.to_numpy()).all()
stage0, kind, reliable = stg["stage"], cal.kind.to_numpy(), cal.reliable.to_numpy().astype(bool)
wins = season_windows(cfg); starts = [w[0] for w in wins]
et0 = W[:, :, wxc.index("et0_mm")].astype(np.float64); rain = W[:, :, wxc.index(C["rain_source"])].astype(np.float64)
sm1 = W[:, :, wxc.index("sm1")].astype(np.float64)
ndvi = I.interp_rows(X[:, :, ch.index("NDVI")], M[:, :, 0].astype(bool))
cls, reg = meta.class_idx.to_numpy(), meta.region_id.to_numpy()
lab = ((meta.split == "train") & (cls >= 0)).to_numpy()
crops = [c for c in C["crops"] if c in names]; crop_of = np.full(N, "", object)
for c in crops: crop_of[lab & (cls == names.index(c))] = c
awc = np.array([C["awc_mm_per_m"]["by_region"].get(int(r), C["awc_mm_per_m"]["default"]) for r in reg], float)
EFF = C["eff_rain"]

def prepare(stage, crop_cfg_of=None, kc_scale=1.0, crop_override=None):
    """Per-field Kc / growth / active / root depth / p, built crop by crop."""
    kc = np.full((N, T), np.nan, np.float32); gr = np.full((N, T), np.nan, np.float32); zr = np.full((N, 2), 1.0); p = np.full(N, 0.55)
    for c in crops:
        cc = C["crops"][c]; rows = np.where(crop_of == c)[0]
        if crop_override is not None:
            if cc.get("method") == "ndvi": continue
            cc = C["crops"][crop_override]; rows = rows
        if not len(rows): continue
        ok = rows if cc.get("method") == "ndvi" else rows[kind[rows] == CYCLE]
        if cc.get("method") == "ndvi": ok = rows[kind[rows] != INVALID]
        k, g, _ = I.crop_inputs(stage[ok], ndvi[ok], cc); kc[ok] = k; gr[ok] = g; zr[ok] = cc["zr"]; p[ok] = cc["p"]
    return kc * kc_scale, gr, np.isfinite(kc), zr, p

def simulate(stage=None, kc_scale=1.0, et0_scale=1.0, awc_scale=1.0, rain_fraction=None, crop_override=None, irrigate=True):
    kc, gr, act, zr, p = prepare(stage0 if stage is None else stage, kc_scale=kc_scale, crop_override=crop_override)
    eff = dict(EFF); eff["fraction"] = EFF["fraction"] if rain_fraction is None else rain_fraction
    res = I.run_balance(kc, gr, act, et0 * et0_scale, rain, awc * awc_scale, zr, p, eff, C["soon_ratio"], C["max_application_mm"],
                        C["application_efficiency"], irrigate, C["initial_depletion_frac"], step)
    res["kc"] = kc; return res

base = simulate(); use = np.isfinite(base["etc"]).any(1)
summ = I.seasonal_summary(base)
print(f"{use.sum()} fields with a crop and a usable calendar ({', '.join(f'{c}: {(use & (crop_of == c)).sum()}' for c in crops)})")

# ---------------- outputs for the app
zone = np.full(N, "", object)
zf = interim / "command_area.geojson"; bf = interim / "fields_buffered.parquet"
if zf.exists() and bf.exists():
    import geopandas as gpd
    zones = gpd.read_file(zf); buf = gpd.read_parquet(bf)[["field_id", "geometry"]]
    pts = gpd.GeoDataFrame(buf[["field_id"]], geometry=buf.geometry.representative_point(), crs=buf.crs)
    j = gpd.sjoin(pts, zones[["zone", "geometry"]].to_crs(buf.crs), predicate="within", how="left").drop_duplicates("field_id")
    zone = pd.Series(meta.field_id.map(dict(zip(j.field_id, j.zone))).fillna("").to_numpy(), dtype=object).to_numpy()
area = meta["area_m2"].to_numpy(float) if "area_m2" in meta.columns else np.full(N, np.nan)
np.savez_compressed(proc / "irrigation.npz", field_id=meta.field_id.to_numpy(), status=base["status"], etc=base["etc"], pe=base["pe"], kc=base["kc"],
                    ratio=base["ratio"], irr_net=base["irr_net"], irr_gross=base["irr_gross"], dr_end=base["dr_end"], use=use)
fi, wi = np.where(np.isfinite(base["etc"]))
long = pd.DataFrame({"field_id": meta.field_id.to_numpy()[fi], "window": wi, "window_start": [starts[w].isoformat() for w in wi], "crop": crop_of[fi],
                     "region": reg[fi], "zone": zone[fi], "stage": [STAGE_NAMES[int(s)] for s in stage0[fi, wi]], "calendar_reliable": reliable[fi],
                     "kc": base["kc"][fi, wi], "et0_mm": et0[fi, wi].astype(np.float32), "rain_mm": rain[fi, wi].astype(np.float32), "eff_rain_mm": base["pe"][fi, wi],
                     "etc_mm": base["etc"][fi, wi], "net_requirement_mm": np.maximum(base["etc"][fi, wi] - base["pe"][fi, wi], 0),
                     "depletion_ratio": base["ratio"][fi, wi], "status": base["status"][fi, wi],
                     "status_name": [I.STATUS_NAMES[int(s)] for s in base["status"][fi, wi]],
                     "irrigation_net_mm": base["irr_net"][fi, wi], "irrigation_gross_mm": base["irr_gross"][fi, wi], "area_m2": area[fi]})
long.to_parquet(proc / "advisory.parquet")

# ---------------- report pieces
out = ["# Phase 7: water deficit and irrigation advisory\n",
       "**What this is.** For each surveyed field and 8-day window: crop water demand ETc = Kc x ET0 (FAO-56, Kc from the Phase 5 growth stages), effective rainfall, "
       "a root-zone water balance, and an advisory class: *no irrigation needed* / *irrigate soon* (projected depletion >= %d%% of readily available water) / *irrigate urgently* "
       "(>= 100%%, irrigation due this window).\n" % round(100 * C["soon_ratio"]),
       "**What it is not.** There are no irrigation records, so the schedule is SIMULATED: soil at field capacity at sowing, then irrigate whenever depletion would pass the allowable limit. "
       "It says when a well-managed field would need water, not when farmers irrigated, and the status of an individual field drifts with its unknown real irrigation dates; "
       "the zone totals are more dependable than any single field. Crop = survey label (development choice); soil water capacity is a regional default, not a soil map; "
       "everything is validated for plausibility only (sections below), never against measured irrigation.\n"]
par = pd.DataFrame({c: {"Kc ini/mid/end": ("NDVI-based (%.2f x (NDVI-%.2f))" % (v["ndvi_slope"], v["ndvi_offset"])) if v.get("method") == "ndvi" else "/".join(f"{x:.2f}" for x in v["kc"]),
                        "root depth m": "-".join(f"{x:.1f}" for x in v["zr"]), "depletion p": f"{v['p']:.2f}"} for c, v in C["crops"].items() if c in crops}).T
out.append("## Parameters used (FAO-56; verify against Tables 12 and 22 before quoting)\n" + md_table(par, "{:.2f}") +
           f"\nSoil water capacity {C['awc_mm_per_m']['default']} mm/m, effective rain = {EFF['fraction']:.0%} above {EFF['min_window_mm']:g} mm per window, "
           f"irrigation efficiency {C['application_efficiency']:.0%}, max single application {C['max_application_mm']} mm net.\n")

rows = []; flags = []
for c in crops:
    m = use & (crop_of == c)
    if C["require_reliable_for_stats"]: m = m & reliable
    if m.sum() < 5: continue
    e, pe_, nr, ir, ig, ni, aw = (summ[k][m] for k in ["etc", "pe", "net_req", "irr_net", "irr_gross", "n_irrigations", "active_windows"])
    lo, hi = np.percentile(e, [10, 90]); exp = C["expected_seasonal_etc_mm"].get(c)
    rows.append({"crop": c, "fields": int(m.sum()), "crop_days": f"{aw.mean() * step:.0f}", "ETc mm": f"{e.mean():.0f} ({lo:.0f}-{hi:.0f})", "eff. rain mm": f"{pe_.mean():.0f}",
                 "net requirement mm": f"{nr.mean():.0f}", "simulated irrigations": f"{ni.mean():.1f}", "net irrigation mm": f"{ir.mean():.0f}", "gross irrigation mm": f"{ig.mean():.0f}"})
    if exp: flags.append(f"- {'PASS' if exp[0] <= e.mean() <= exp[1] else 'WARN'}: {c}: mean seasonal ETc {e.mean():.0f} mm within {exp[0]}-{exp[1]} mm")
out.append("## Seasonal totals per crop (fields with an observed NDVI peak)\n" + md_table(pd.DataFrame(rows).set_index("crop"), "{}") +
           "\nSeasonal totals cover only each field's own crop windows. Plausibility ranges are approximate literature values for northern India:\n" + "\n".join(flags) + "\n")

sh = []
for c in crops:
    m = use & (crop_of == c); s = base["status"][m]; s = s[s >= 0]
    if len(s): sh.append({"crop": c, "field_windows": len(s), **{I.STATUS_NAMES[k]: (s == k).mean() for k in (I.NONE, I.SOON, I.URGENT)}})
out.append("## Advisory classes (share of field-windows while the crop is in the field)\n" + md_table(pd.DataFrame(sh).set_index("crop"), "{:.3f}") + "\n")

# independent check: rain-only depletion should track ERA5 surface soil moisture negatively
ro = simulate(irrigate=False); rhos = {c: [] for c in crops}
for i in np.where(use)[0]:
    ok = np.isfinite(ro["ratio"][i]) & np.isfinite(sm1[i])
    if ok.sum() >= 8 and np.nanstd(ro["ratio"][i][ok]) > 0 and np.nanstd(sm1[i][ok]) > 0: rhos[crop_of[i]].append(spearmanr(ro["ratio"][i][ok], sm1[i][ok])[0])
chk = pd.DataFrame({c: {"fields": str(len(v)), "median rho": f"{np.nanmedian(v):.2f}" if v else "n/a", "share negative": f"{np.mean(np.array(v) < 0):.2f}" if v else "n/a"} for c, v in rhos.items()}).T
out.append("## Check 1: does the no-irrigation depletion track independent soil moisture? (per-field Spearman over time, ERA5-Land surface layer)\n" + md_table(chk, "{}") +
           "\nExpected negative (drier soil = more depletion). Both curves share the winter-to-spring drying trend, so this confirms the direction of the physics, not the accuracy of the numbers.\n")

mp = proc / "modis_et.npz"
if mp.exists():
    z = np.load(mp); assert (z["field_id"] == meta.field_id.to_numpy()).all(); mod = z["et"]; mr = []
    for c in crops:
        for r in np.unique(reg[use & (crop_of == c)]):
            m = use & (crop_of == c) & (reg == r) & reliable
            if m.sum() < 20: continue
            e = base["etc"][m]; mo = np.where(np.isfinite(e), mod[m], np.nan); ok = np.isfinite(e).sum(0) >= 10
            if ok.sum() < 6: continue
            x, y = np.nanmean(e[:, ok], 0), np.nanmean(mo[:, ok], 0); g = np.isfinite(x) & np.isfinite(y)
            if g.sum() >= 6: mr.append({"crop": c, "region": int(r), "fields": int(m.sum()), "windows": int(g.sum()), "rho_shape": spearmanr(x[g], y[g])[0], "ETc/MODIS ET": x[g].sum() / max(y[g].sum(), 1e-6)})
    out.append("## Check 2: ETc against MODIS actual ET (independent satellite product, 500 m)\n" + (md_table(pd.DataFrame(mr).set_index(["crop", "region"]), "{:.2f}") if mr else "not enough overlapping data.") +
               "\nMODIS pixels (500 m) mix many small fields and bare soil, and MODIS gives actual ET (stressed or not), so expect the SHAPE (rho) to agree better than the magnitude.\n")
else:
    out.append("## Check 2: MODIS ET\nNot run: `python scripts/33_extract_modis_et.py` creates data/processed/modis_et.npz (needs Earth Engine); re-run this script afterwards.\n")

# sensitivity
S = C["sensitivity"]; scen = {"baseline": {}, f"Kc -{S['kc']:.0%}": dict(kc_scale=1 - S["kc"]), f"Kc +{S['kc']:.0%}": dict(kc_scale=1 + S["kc"]),
                              f"ET0 -{S['et0']:.0%}": dict(et0_scale=1 - S["et0"]), f"ET0 +{S['et0']:.0%}": dict(et0_scale=1 + S["et0"]),
                              f"soil capacity -{S['awc']:.0%}": dict(awc_scale=1 - S["awc"]), f"soil capacity +{S['awc']:.0%}": dict(awc_scale=1 + S["awc"]),
                              f"effective rain {S['rain_fraction'][0]:.0%}": dict(rain_fraction=S["rain_fraction"][0]), f"effective rain {S['rain_fraction'][1]:.0%}": dict(rain_fraction=S["rain_fraction"][1]),
                              f"harvest {S['harvest_windows_earlier']} window earlier": dict(stage=I.shift_harvest_earlier(stage0, S["harvest_windows_earlier"])),
                              "every stage-based crop treated as wheat": dict(crop_override="Wheat")}
tab_etc, tab_irr, base_means = {}, {}, {}
for name, kw in scen.items():
    r = simulate(**kw); s_ = I.seasonal_summary(r)
    for c in crops:
        m = use & (crop_of == c)
        if not m.any(): continue
        e_, i_ = np.nanmean(s_["etc"][m]), np.nanmean(s_["irr_net"][m])
        if name == "baseline": base_means[c] = (e_, i_)
        tab_etc.setdefault(name, {})[c] = 100 * (e_ / max(base_means[c][0], 1e-6) - 1); tab_irr.setdefault(name, {})[c] = 100 * (i_ / max(base_means[c][1], 1e-6) - 1)
sens_e, sens_i = pd.DataFrame(tab_etc).T.drop("baseline"), pd.DataFrame(tab_irr).T.drop("baseline")
out.append("## Sensitivity: % change in the season mean per crop when one assumption moves\n**Seasonal ETc**\n" + md_table(sens_e, "{:+.1f}") + "\n**Seasonal net irrigation**\n" + md_table(sens_i, "{:+.1f}") +
           "\nETc changes in proportion to Kc and ET0 (about 10% for a 10% shift). Irrigation depth reacts more strongly because it is the small remainder after rain and soil storage. "
           "'Treated as wheat' shows how much the crop map matters; sugarcane is NDVI-based and excluded from that row.\n")

# canal zones
zt = None
if (zone != "").any():
    z_rows = []
    for zn in sorted(set(zone[use]) - {""}):
        m = use & (zone == zn)
        if m.sum() == 0: continue
        gross = np.nansum(base["irr_gross"][m], 1); vol = np.nansum(base["irr_gross"][m] * (area[m, None] / 1000.0), 0)
        z_rows.append({"zone": zn, "fields": int(m.sum()), "mean gross mm per season": gross.mean(), "peak window (mm gross per field)": np.nanmax(np.nanmean(base["irr_gross"][m], 0)),
                       "surveyed volume m3 (season)": np.nansum(vol)})
    zt = pd.DataFrame(z_rows).set_index("zone") if z_rows else None
if zt is not None:
    out.append("## Canal zones (surveyed fields only)\n" + md_table(zt, "{:.1f}") + "\nOnly labelled fields inside the pilot area are counted, so the volumes are for the SURVEYED sample, not the whole command area; "
               "scaling to the full area needs the Phase 4 crop map applied to every field. Zones are OSM canal-distance bands, not an official command-area layer.\n")
else:
    out.append("## Canal zones\nNo field/zone overlap (run scripts/04_command_area.py for the pilot area).\n")
out.append("Figures: figures/phase7_examples.png, figures/phase7_status_by_window.png, figures/phase7_sensitivity.png, figures/phase7_zone_demand.png, figures/phase7_status_map.png\n"
           "Not done: no ML refinement of Kc (would need measured ET or irrigation records); no soil map; no sub-field variation (field-mean inputs).\n")
(rep / "phase7_irrigation.md").write_text("\n".join(out)); print("\n".join(out))

# ---------------- figures
col = {I.NONE: "#9ecae1", I.SOON: "#fdae6b", I.URGENT: "#de2d26"}
fig, axs = plt.subplots(2, 3, figsize=(15, 6), sharex=True); rng = np.random.default_rng(0)
for k, c in enumerate([x for x in ["Wheat", "Mustard", "Maize"] if x in crops][:3]):
    cand = np.where(use & (crop_of == c) & reliable)[0]
    if not len(cand): continue
    i = cand[np.argsort(summ["etc"][cand])[len(cand) // 2]]; t = np.arange(T); ok = np.isfinite(base["etc"][i])
    axs[0, k].bar(t, np.nan_to_num(base["pe"][i]), color="#4292c6", label="effective rain"); axs[0, k].plot(t[ok], base["etc"][i][ok], "k-o", ms=3, label="ETc"); axs[0, k].set_title(f"{c} field {meta.field_id[i]}")
    axs[1, k].plot(t[ok], base["ratio"][i][ok], "k-", lw=1); axs[1, k].axhline(1, color="#de2d26", ls="--", lw=.8); axs[1, k].axhline(C["soon_ratio"], color="#fdae6b", ls="--", lw=.8)
    ir = base["irr_net"][i] > 0; axs[1, k].scatter(t[ir], base["ratio"][i][ir], marker="v", color="#de2d26", zorder=3, label="irrigation (simulated)"); axs[1, k].set_xlabel("8-day window")
axs[0, 0].set_ylabel("mm per window"); axs[1, 0].set_ylabel("projected depletion / RAW"); axs[0, 0].legend(fontsize=7); axs[1, 0].legend(fontsize=7)
fig.tight_layout(); fig.savefig(rep / "figures/phase7_examples.png", dpi=130); plt.close(fig)

fig, axs = plt.subplots(1, len(crops), figsize=(4 * len(crops), 3.2), sharey=True)
for ax, c in zip(np.atleast_1d(axs), crops):
    m = use & (crop_of == c); s = base["status"][m]; bottom = np.zeros(T)
    for k in (I.NONE, I.SOON, I.URGENT):
        sh_ = (s == k).sum(0) / np.maximum((s >= 0).sum(0), 1); ax.bar(range(T), sh_, bottom=bottom, color=col[k], width=1.0, label=I.STATUS_NAMES[k]); bottom += sh_
    ax.set_title(f"{c} (n={int(m.sum())})"); ax.set_xlabel("8-day window")
np.atleast_1d(axs)[0].legend(fontsize=6, loc="lower left"); fig.tight_layout(); fig.savefig(rep / "figures/phase7_status_by_window.png", dpi=130); plt.close(fig)

fig, axs = plt.subplots(1, 2, figsize=(11, 4), sharey=True); c0 = "Wheat" if "Wheat" in sens_e.columns else sens_e.columns[0]
for ax, tb, ttl in [(axs[0], sens_e, "seasonal ETc"), (axs[1], sens_i, "seasonal net irrigation")]:
    ax.barh(tb.index, tb[c0], color="#3b7"); ax.axvline(0, color="k", lw=.8); ax.set_title(f"{c0}: % change in {ttl}")
fig.tight_layout(); fig.savefig(rep / "figures/phase7_sensitivity.png", dpi=130); plt.close(fig)

fig, ax = plt.subplots(figsize=(7, 3.6))
if (zone != "").any():
    for zn in sorted(set(zone[use]) - {""}):
        m = use & (zone == zn)
        if m.any(): ax.plot(np.nanmean(base["irr_gross"][m], 0), label=f"{zn} (n={int(m.sum())})")
    ax.set_xlabel("8-day window"); ax.set_ylabel("mean gross irrigation, mm per surveyed field"); ax.legend(fontsize=7)
else: ax.text(0.5, 0.5, "no canal-zone overlap", ha="center")
fig.tight_layout(); fig.savefig(rep / "figures/phase7_zone_demand.png", dpi=130); plt.close(fig)

try:
    import geopandas as gpd
    buf = gpd.read_parquet(bf)[["field_id", "geometry"]]; buf["i"] = buf.field_id.map({f: i for i, f in enumerate(meta.field_id)})
    aoi = gpd.read_file(interim / "aoi.geojson") if (interim / "aoi.geojson").exists() else None
    if aoi is not None: buf = buf[buf.within(aoi.unary_union)]
    sel_w = [w for w in (12, 16, 20) if w < T]; fig, axs = plt.subplots(1, len(sel_w), figsize=(5 * len(sel_w), 5))
    for ax, w in zip(np.atleast_1d(axs), sel_w):
        s = np.where(use[buf.i.to_numpy()], base["status"][buf.i.to_numpy(), w], -9)
        buf.plot(ax=ax, color=[col.get(int(v), "#dddddd") for v in s], linewidth=0); ax.set_title(f"window {w} ({starts[w].strftime('%d %b')})"); ax.set_axis_off()
    fig.suptitle("advisory status of surveyed fields (grey = no crop label / calendar)"); fig.tight_layout(); fig.savefig(rep / "figures/phase7_status_map.png", dpi=130); plt.close(fig)
except Exception as e:
    print("status map skipped:", e)
