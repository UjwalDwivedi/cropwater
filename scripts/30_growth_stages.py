"""Phase 5: growth stage per field and 8-day window from the optical curve, validated against crop calendars
and against the radar (an independent sensor that sees through fog)."""
import argparse, datetime as dt, json
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.stats import spearmanr
from _common import load_config
from cropwater.data import load_dataset
from cropwater.phenology import detect_stages, gapfill_smooth, STAGE_NAMES, KIND_NAMES, CYCLE, STANDING, BARE, INVALID, OFF, INI, DEV, MID, LATE
from cropwater.audit import md_table

ap = argparse.ArgumentParser(); ap.add_argument("--root", default=".")
a = ap.parse_args()
d = load_dataset(a.root); cfg = d["cfg"]; P = cfg["phenology"]
X, M, meta, man = d["X"], d["M"], d["meta"], d["manifest"]
ch, names = man["channels"], man["classes"]; T = X.shape[1]
starts = [dt.date.fromisoformat(w[0]) for w in man["windows"]]; step = cfg["season"]["window_days"]
mid = lambda i: starts[int(i)] + dt.timedelta(days=step // 2)
end = lambda i: starts[int(i)] + dt.timedelta(days=step)
fmt = lambda i: "-" if i is None or np.isnan(i) else mid(round(i)).strftime("%d %b")
proc = Path(a.root) / cfg["paths"]["processed"]; rep = Path(a.root) / cfg["paths"]["reports"]; (rep / "figures").mkdir(parents=True, exist_ok=True)

ndvi = X[:, :, ch.index("NDVI")]
stage, frac, cal = detect_stages(ndvi, M[:, :, 0], P["min_obs_windows"], P["min_amplitude"], P["standing_ndvi"], P["reliable_peak_obs_frac"])
np.savez_compressed(proc / "stages.npz", stage=stage, frac=frac, field_id=meta.field_id.to_numpy())
tab = pd.DataFrame({"field_id": meta.field_id.to_numpy(), "kind": cal["kind"], "sow_win": cal["sow"], "peak_win": cal["peak"], "harvest_win": cal["eos"],
                    "reliable": cal["reliable"], "peak_obs_frac": cal["peak_obs_frac"], "n_obs": cal["n_obs"]})
tab["season_days"] = np.where(tab.kind == CYCLE, (tab.harvest_win - tab.sow_win + 1) * step, np.nan)
tab.to_parquet(proc / "stage_calendar.parquet")

lab = ((meta.split == "train") & (meta.class_idx >= 0)).to_numpy(); cls = meta.class_idx.to_numpy(); reg = meta.region_id.to_numpy()
out = ["# Phase 5: growth stages\n",
       "Stages follow FAO-56 (initial, development, mid-season, late-season) so Phase 7 can use them for crop coefficients. "
       "They come from each field's own NDVI curve over the whole season (retrospective); no stage labels exist, so the checks below are plausibility checks.\n",
       "## What the curves look like (all fields)\n" + md_table(pd.Series({KIND_NAMES[k]: int((cal['kind'] == k).sum()) for k in [CYCLE, STANDING, BARE, INVALID]}).to_frame("fields"), "{:.0f}"),
       f"\nReliable calendars (peak actually observed): {cal['reliable'].mean():.1%} of fields.\n"]

rows = []
for c, nm in enumerate(names):
    s = lab & (cls == c)
    if s.sum() == 0: continue
    cy = s & (cal["kind"] == CYCLE) & cal["reliable"]
    q = lambda arr, p_: np.nanpercentile(arr, p_) if len(arr) else np.nan
    sd = tab.season_days[cy]
    rows.append({"class": nm, "n": int(s.sum()), "crop_cycle": (cal["kind"][s] == CYCLE).mean(), "standing": (cal["kind"][s] == STANDING).mean(),
                 "flat_low": (cal["kind"][s] == BARE).mean(), "reliable": cal["reliable"][s].mean(),
                 "sowing": fmt(np.median(cal["sow"][cy])) if cy.any() else "-", "peak": fmt(np.median(cal["peak"][cy])) if cy.any() else "-",
                 "harvest": fmt(np.median(cal["eos"][cy])) if cy.any() else "-", "days_median": q(sd, 50), "days_p25": q(sd, 25), "days_p75": q(sd, 75)})
cal_tab = pd.DataFrame(rows).set_index("class")
out.append("## Calendar per surveyed crop (reliable crop-cycle fields; sowing = pre-season NDVI minimum, harvest = NDVI back near its post-season level)\n" + md_table(cal_tab, "{:.2f}"))

checks = []
year = lambda m: starts[0].year if m >= 10 else starts[0].year + 1
for crop, e in P["expected"].items():
    if crop not in names: continue
    s = lab & (cls == names.index(crop)) & (cal["kind"] == CYCLE) & cal["reliable"]
    if s.sum() < 30: checks.append(("SKIP", f"{crop}: fewer than 30 reliable fields", "")); continue
    lo, hi = [dt.date(year(int(x[:2])), int(x[:2]), int(x[3:])) for x in e["peak"]]
    pk = mid(np.median(cal["peak"][s])); dd = float(np.median(tab.season_days[s]))
    checks.append(("PASS" if lo <= pk <= hi else "WARN", f"{crop}: median peak date within {e['peak'][0]}..{e['peak'][1]}", f"{pk:%d %b}"))
    checks.append(("PASS" if e["days"][0] <= dd <= e["days"][1] else "WARN", f"{crop}: median season length within {e['days'][0]}-{e['days'][1]} days", f"{dd:.0f} d"))
for crop, kind, want in [("Sugarcane", STANDING, 0.5), ("Fallow", BARE, 0.5)]:
    if crop in names:
        sh = (cal["kind"][lab & (cls == names.index(crop))] == kind).mean()
        checks.append(("PASS" if sh >= want else "WARN", f"{crop}: at least {want:.0%} classed as '{KIND_NAMES[kind]}'", f"{sh:.0%}"))
out.append("\n## Plausibility checks (WARN = look at the figures; not an accuracy score)\n" + "\n".join(f"- {s}: {n} ({v})" for s, n, v in checks))

dr = []
for c, nm in enumerate(names):
    s_ = lab & (cls == c) & (cal["kind"] == CYCLE) & cal["reliable"]
    if s_.sum() >= 30:
        dd = {g: np.median((stage[s_] == g).sum(1)) * step for g in [INI, DEV, MID, LATE]}
        dr.append({"class": nm, "n": int(s_.sum()), "initial": dd[INI], "development": dd[DEV], "mid": dd[MID], "late": dd[LATE], "total": sum(dd.values())})
out.append("\n## Median stage durations in days (compare with FAO-56 Table 11: roughly 20-30 / 25-40 / 40-60 / 30 for warm-climate wheat)\n"
           "NDVI saturates early, so 'mid-season' may come out long and 'development' short; Phase 7 tests how much that matters.\n" + (md_table(pd.DataFrame(dr).set_index("class"), "{:.0f}") if dr else "not enough fields"))

if "Wheat" in names:
    s = lab & (cls == names.index("Wheat")) & (cal["kind"] == CYCLE) & cal["reliable"]
    r = [{"region": int(g), "n": int((s & (reg == g)).sum()), "sowing": fmt(np.median(cal["sow"][s & (reg == g)])), "peak": fmt(np.median(cal["peak"][s & (reg == g)])),
          "harvest": fmt(np.median(cal["eos"][s & (reg == g)]))} for g in np.unique(reg[s]) if (s & (reg == g)).sum() >= 20]
    out.append("\n## Wheat calendar by region\n" + (md_table(pd.DataFrame(r).set_index("region"), "{:.0f}") if r else "not enough reliable wheat fields per region"))

# independent check: inside each field's OWN sowing-to-harvest span, does radar (which sees through fog) agree on timing?
# (a whole-season VH maximum is useless here: it sits in October on wet soil, long before the crop peak)
nd_s, _ = gapfill_smooth(ndvi, M[:, :, 0], P["min_obs_windows"])
vh, vok = gapfill_smooth(X[:, :, ch.index("VH_db")], M[:, :, 1], 4)
steepest_fall = lambda curve, pk: pk + 1 + int(np.argmin(np.diff(curve[pk:])))
rr = []
for c, nm in enumerate(names):
    idx = np.where(lab & (cls == c) & (cal["kind"] == CYCLE) & cal["reliable"] & vok & (cal["peak"] < T - 3))[0]
    if len(idx) < 30: continue
    v_pk = np.array([cal["sow"][i] + int(vh[i, cal["sow"][i]:cal["eos"][i] + 1].argmax()) for i in idx])
    v_fall = np.array([steepest_fall(vh[i], cal["peak"][i]) for i in idx]); n_fall = np.array([steepest_fall(nd_s[i], cal["peak"][i]) for i in idx])
    rr.append({"class": nm, "n": len(idx), "rho_peak": spearmanr(cal["peak"][idx], v_pk)[0], "lag_peak(VH-NDVI)": float(np.median(v_pk - cal["peak"][idx])),
               "rho_harvest_drop": spearmanr(n_fall, v_fall)[0], "lag_drop(VH-NDVI)": float(np.median(v_fall - n_fall))})
out.append("\n## Cross-check with radar (independent sensor), inside each field's own sowing-to-harvest span\n"
           + (md_table(pd.DataFrame(rr).set_index("class"), "{:.2f}") if rr else "not enough fields") +
           "\nrho_peak: does the VH peak fall at about the same time as the NDVI peak? rho_harvest_drop: do VH and NDVI fall fastest at the same time (harvest)? "
           "Positive correlations mean two different sensors agree; lags of 1-3 windows are normal. Near-zero correlations would mean the optical calendars are NOT confirmed.\n")

# stage share per window, for the main surveyed crops
fig, axs = plt.subplots(1, 4, figsize=(18, 3.6), sharey=True)
cols = {OFF: "#dddddd", INI: "#c7e9c0", DEV: "#74c476", MID: "#238b45", LATE: "#e6a23c"}
for ax, nm in zip(axs, [n for n in ["Wheat", "Mustard", "Maize", "Sugarcane"] if n in names][:4]):
    s = lab & (cls == names.index(nm)) & cal["reliable"]
    if s.sum() == 0: continue
    bottom = np.zeros(T)
    for g in [OFF, INI, DEV, MID, LATE]:
        share = (stage[s] == g).mean(0); ax.bar(range(T), share, bottom=bottom, color=cols[g], width=1.0, label=STAGE_NAMES[g]); bottom += share
    ax.set_title(f"{nm} (n={int(s.sum())})"); ax.set_xlabel("8-day window")
axs[0].legend(fontsize=7, loc="lower left"); fig.tight_layout(); fig.savefig(rep / "figures/phase5_stage_share.png", dpi=130); plt.close(fig)

rng = np.random.default_rng(0); picks = []
for nm in [n for n in ["Wheat", "Mustard", "Maize", "Sugarcane", "Fallow", "Pulses"] if n in names]:
    s = np.where(lab & (cls == names.index(nm)) & cal["reliable"])[0]
    if len(s): picks.append((nm, int(rng.choice(s))))
fig, axs = plt.subplots(2, 3, figsize=(15, 6.5), sharey=True)
for ax, (nm, i) in zip(axs.ravel(), picks):
    for t in range(T):
        if stage[i, t] != OFF: ax.axvspan(t - 0.5, t + 0.5, color=cols[int(stage[i, t])], alpha=0.5, lw=0)
    ax.plot(nd_s[i], "k-", label="smoothed NDVI"); ax.plot(np.where(M[i, :, 0], ndvi[i], np.nan), "o", ms=4, color="tab:blue", label="observed")
    ax.set_title(f"{nm} field {int(meta.field_id[i])}"); ax.set_xlabel("8-day window")
axs.ravel()[0].legend(fontsize=7); fig.tight_layout(); fig.savefig(rep / "figures/phase5_examples.png", dpi=130); plt.close(fig)

out.append("Figures: figures/phase5_stage_share.png (stage mix per window), figures/phase5_examples.png (random reliable fields with their stages shaded).\n"
           "Limitations: retrospective (needs the whole season, so a live in-season version would be a different, causal algorithm); sowing is proxied by the pre-season NDVI minimum; "
           "in fog-hit windows the optical curve is interpolated, so fields whose peak falls in a gap are flagged unreliable.\n")
(rep / "phase5_stages.md").write_text("\n".join(out)); print("\n".join(out))
