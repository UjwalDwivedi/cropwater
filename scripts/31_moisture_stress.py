"""Phase 6: moisture-stress index per field and window, with validation against independent weather data and the other sensor."""
import argparse, warnings
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from _common import load_config
from cropwater.data import load_dataset
from cropwater.phenology import CYCLE, STANDING, DEV, MID, LATE
from cropwater import stress as St
from cropwater.audit import md_table

warnings.filterwarnings("ignore")
ap = argparse.ArgumentParser(); ap.add_argument("--root", default=".")
a = ap.parse_args()
d = load_dataset(a.root); cfg = d["cfg"]; S = cfg["stress"]
X, M, W, meta, sp, man = d["X"], d["M"], d["W"], d["meta"], d["splits"], d["manifest"]
ch, names, wxc = man["channels"], man["classes"], man["wx_channels"]; N, T = X.shape[:2]
proc = Path(a.root) / cfg["paths"]["processed"]; rep = Path(a.root) / cfg["paths"]["reports"]; (rep / "figures").mkdir(parents=True, exist_ok=True)
stg = np.load(proc / "stages.npz"); cal = pd.read_parquet(proc / "stage_calendar.parquet")
assert (stg["field_id"] == meta.field_id.to_numpy()).all() and (cal.field_id.to_numpy() == meta.field_id.to_numpy()).all()
stage = stg["stage"]

# crop used to group peers: the SURVEY label during development (so the stress method is judged apart from classifier errors).
# Fields without a label have no crop yet and are skipped; the deployed pipeline will use predicted crops.
cls, reg = meta.class_idx.to_numpy(), meta.region_id.to_numpy()
lab = ((meta.split == "train") & (cls >= 0)).to_numpy()
sup_idx = [names.index(c) for c in S["crops"] if c in names]
is_sup = np.isin(cls, sup_idx) & lab
valid_kind = np.isin(cal.kind.to_numpy(), [CYCLE, STANDING]) & cal.reliable.to_numpy()
fld = is_sup & valid_kind
stage_ok = np.isin(stage, [DEV, MID, LATE])
bins = St.aligned_bins(cal.peak_win.to_numpy(), cal.kind.to_numpy(), T)
key_reg = np.where(fld, cls * 100 + np.maximum(reg, 0), -1); key_pool = np.where(fld, cls * 100 + 99, -1)

ndvi, ndwi, vh = (X[:, :, ch.index(c)] for c in ["NDVI", "NDWI", "VH_db"])
obs_o, obs_s = M[:, :, 0] & stage_ok & fld[:, None], M[:, :, 1] & stage_ok & fld[:, None]
def component(values, ok, floor):
    env = {**St.build_envelopes(values, ok, bins, key_reg, S["q_low"], S["q_high"], S["min_obs_per_bin"], S["min_peers_region"]),
           **St.build_envelopes(values, ok, bins, key_pool, S["q_low"], S["q_high"], S["min_obs_per_bin"], 30)}
    s, pooled = St.stress_from_envelope(values, ok, bins, key_reg, key_pool, env, floor)
    return s, pooled, env
s_n, pooled, env_n = component(ndvi, obs_o, S["floors"]["ndvi"]); s_w, _, _ = component(ndwi, obs_o, S["floors"]["ndwi"]); s_v, _, _ = component(vh, obs_s, S["floors"]["vh"])
s_opt = np.where(np.isfinite(s_n) & np.isfinite(s_w), S["w_ndvi"] * s_n + S["w_ndwi"] * s_w, np.nan)
stress = np.where(np.isfinite(s_opt), s_opt, s_v).astype(np.float32)
source = np.where(np.isfinite(s_opt), 0, np.where(np.isfinite(s_v), 1, -1)).astype(np.int8)
cls_s = np.where(np.isfinite(stress), np.digitize(np.nan_to_num(stress), S["class_edges"]), -1).astype(np.int8)
sw = np.select([stage == DEV, stage == MID, stage == LATE], [S["stage_weight"]["development"], S["stage_weight"]["mid"], S["stage_weight"]["late"]], 0.0)
with np.errstate(all="ignore"): burden = np.nanmean(np.where(np.isfinite(stress), stress * sw, np.nan), axis=1)
np.savez_compressed(proc / "stress.npz", stress=stress, stress_class=cls_s, source=source, burden=burden.astype(np.float32), field_id=meta.field_id.to_numpy())

CN = ["none", "mild", "moderate", "severe"]
rows = []
for c in sup_idx:
    m = (cls == c) & fld; f = np.isfinite(stress[m]); 
    if f.sum() == 0: continue
    v = cls_s[m][f]
    rows.append({"crop": names[c], "fields": int(m.sum()), "field_windows": int(f.sum()), **{n_: float((v == i).mean()) for i, n_ in enumerate(CN)},
                 "sar_sourced": float((source[m][f] == 1).mean()), "pooled_envelope_fields": float(pooled[m].mean())})
dist = pd.DataFrame(rows).set_index("crop")

# ---- validation 1: independent weather (soil moisture, rain, water demand), anomalies within crop x region x window
blocks = np.repeat(pd.factorize(sp.block_id.to_numpy())[0][:, None], T, 1)
win = np.tile(np.arange(T), (N, 1)); strata = (cls[:, None] * 10000 + np.maximum(reg, 0)[:, None] * 100 + win)
sm1, rain, et0 = (W[:, :, wxc.index(c)] for c in ["sm1", "rain_chirps_mm", "et0_mm"])
deficit = et0 - rain; deficit3 = sum(np.pad(deficit, ((0, 0), (k, 0)), constant_values=np.nan)[:, :T] for k in range(3))
vrows = []
for c in sup_idx:
    m = ((cls == c) & fld)[:, None] & np.isfinite(stress)
    if m.sum() < 200: continue
    for nm, var in [("soil moisture (ERA5)", sm1), ("rain 8d (CHIRPS)", rain), ("water demand minus rain, 8d", deficit), ("same, 3 windows", deficit3)]:
        r, lo, hi, n = St.demeaned_spearman_block_boot(stress[m], var[m], strata[m], blocks[m], S["boot"])
        vrows.append({"crop": names[c], "variable": nm, "rho": r, "ci_lo": lo, "ci_hi": hi, "n": n,
                      "expected_sign": "-" if nm.startswith(("soil", "rain")) else "+", "interval_excludes_0": "yes" if (lo > 0 or hi < 0) else "no"})
val = pd.DataFrame(vrows)
# ---- validation 2: two different sensors should flag the same fields
arows = []
for c in sup_idx:
    m = ((cls == c) & fld)[:, None] & np.isfinite(s_opt) & np.isfinite(s_v)
    if m.sum() < 200: continue
    r, lo, hi, n = St.demeaned_spearman_block_boot(s_opt[m], s_v[m], strata[m], blocks[m], S["boot"])
    arows.append({"crop": names[c], "rho_optical_vs_radar": r, "ci_lo": lo, "ci_hi": hi, "n": n})
agree = pd.DataFrame(arows)

out = ["# Phase 6: moisture stress\n",
       "**What the index is.** For each field and window in the development, mid and late stages: how far the field's NDVI/NDWI (or radar VH where optical is missing) falls short of the healthy level "
       f"(peers' {int(100 * S['q_high'])}th percentile) relative to the peers' {int(100 * S['q_low'])}th percentile. Peers = same crop, same region, same time relative to the field's own NDVI peak (so sowing dates cancel). "
       "0 = healthy like the best peers, 1 = as bad as the worst 10%. Classes: none <0.25, mild, moderate, severe >=0.75.\n",
       "**What it is not.** No stress labels exist. It is a relative under-performance index: it cannot separate water stress from nutrients, pests, late sowing or poor soil, and a drought hitting all peers equally is invisible to it. "
       "The share of fields flagged is partly set by construction, so only the validation tables below say anything about water.\n",
       "## Stress classes by crop (share of field-windows)\n" + md_table(dist, "{:.3f}"),
       "\n## Validation 1: does stress relate to independent weather? (Spearman of within crop-region-window anomalies, block-bootstrap 95% interval)\n"
       + (md_table(val.set_index(["crop", "variable"]), "{:.3f}") if len(val) else "not enough data") +
       "\nExpected: negative with soil moisture and rain, positive with water demand minus rain. Weather varies little between neighbouring fields and rabi crops are mostly irrigated, so weak correlations are expected; "
       "an interval that excludes zero with the expected sign is supporting evidence, not proof.\n",
       "## Validation 2: do optical and radar flag the same fields?\n" + (md_table(agree.set_index("crop"), "{:.3f}") if len(agree) else "not enough data") +
       "\nTwo independent sensors agreeing on which fields under-perform is the strongest evidence here that the index measures something real.\n",
       "Source of each stress value: optical (NDVI+NDWI) where observed, otherwise radar VH. Peer groups with fewer than "
       f"{S['min_peers_region']} fields in a region fall back to the crop-wide envelope (`pooled_envelope_fields`).\n"]

fig, ax = plt.subplots(figsize=(8, 3.8))
for c in sup_idx:
    m = (cls == c) & fld
    if m.sum(): ax.plot(np.nanmean(np.where(np.isfinite(stress[m]), stress[m], np.nan), 0), label=names[c])
ax.set_xlabel("8-day window"); ax.set_ylabel("mean stress"); ax.legend(fontsize=8); ax.set_title("Mean stress index by window"); fig.tight_layout(); fig.savefig(rep / "figures/phase6_stress_by_window.png", dpi=130); plt.close(fig)
if "Wheat" in names:
    wi = names.index("Wheat"); cand = np.where((cls == wi) & fld & np.isfinite(burden))[0]
    if len(cand) > 10:
        order = cand[np.argsort(burden[cand])]; picks = [order[len(order) // 20], order[len(order) // 2], order[-len(order) // 20]]
        fig, axs = plt.subplots(1, 3, figsize=(15, 3.8), sharey=True)
        for ax, i, ttl in zip(axs, picks, ["low stress", "median", "high stress"]):
            E = env_n.get(int(cls[i] * 100 + max(reg[i], 0)))
            if E is None or np.isfinite(E[:, 0]).sum() < 8: E = env_n.get(int(cls[i] * 100 + 99))
            if E is not None: ax.fill_between(range(T), E[bins[i], 0], E[bins[i], 1], color="#74c476", alpha=0.35, label="peers 10th-75th pct")
            ax.plot(np.where(M[i, :, 0], ndvi[i], np.nan), "o-", color="k", ms=3, label="field NDVI")
            hi = np.where(cls_s[i] >= 2)[0]; ax.plot(hi, np.where(M[i, hi, 0], ndvi[i, hi], np.nan), "o", color="tab:red", ms=7, label="moderate/severe")
            ax.set_title(f"Wheat field {int(meta.field_id[i])}: {ttl}"); ax.set_xlabel("8-day window")
        axs[0].legend(fontsize=7); fig.tight_layout(); fig.savefig(rep / "figures/phase6_examples.png", dpi=130); plt.close(fig)
out.append("Figures: figures/phase6_stress_by_window.png, figures/phase6_examples.png\n")
(rep / "phase6_stress.md").write_text("\n".join(out)); print("\n".join(out))
