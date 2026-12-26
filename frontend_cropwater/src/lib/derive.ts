// Pure presentation rules shared by the map, the field detail and the dashboards.
import {
  DEPLETION_SOON,
  DEPLETION_URGENT,
  FALLOW_ID,
  LOW_RELIABILITY_CLASS_IDS,
  UNCERTAIN_THRESHOLD,
} from "./constants";
import type { ClassDef, FieldCollection, FieldProperties, WindowState } from "./types";

export interface CropLabel {
  uncertain: boolean;
  /** Text to show in place of a hard label */
  label: string;
  top: ClassDef | undefined;
  second: ClassDef | undefined;
  lowReliability: boolean;
}

/** Below 0.7 confidence the UI never shows a hard label, only the two most likely classes. */
export function cropLabel(
  f: Pick<FieldProperties, "crop_id" | "crop" | "confidence" | "probs">,
  classes: ClassDef[],
): CropLabel {
  const ranked = f.probs
    .map((p, i) => ({ p, i }))
    .sort((a, b) => b.p - a.p)
    .map((r) => classes.find((c) => c.id === r.i));
  const top = classes.find((c) => c.id === f.crop_id) ?? ranked[0];
  const second = ranked.find((c) => c && c.id !== top?.id);
  const uncertain = f.confidence < UNCERTAIN_THRESHOLD;
  const label =
    uncertain && top && second
      ? `Uncertain, most likely ${top.name} or ${second.name}`
      : (top?.name ?? f.crop);
  return {
    uncertain,
    label,
    top,
    second,
    lowReliability: LOW_RELIABILITY_CLASS_IDS.includes(f.crop_id),
  };
}

/** -1 no crop, 0 no irrigation needed, 1 soon (>= 0.6 of the limit), 2 urgent (>= 1.0). */
export function statusFromDepletion(ratio: number, hasCrop: boolean) {
  if (!hasCrop) return -1;
  if (ratio >= DEPLETION_URGENT) return 2;
  if (ratio >= DEPLETION_SOON) return 1;
  return 0;
}

export function advisoryExplanation(a: {
  status: number;
  depletionRatio: number;
  etcMm: number;
  effRainMm: number;
}) {
  const pct = Math.round(a.depletionRatio * 100);
  const terms = `ETc ${Math.round(a.etcMm)} mm, effective rain ${Math.round(a.effRainMm)} mm.`;
  if (a.status < 0) return "No standing crop in this window, so no irrigation advice is issued.";
  if (a.status === 2)
    return `Projected root-zone depletion reaches ${pct}% of the allowable limit this window: ${terms}`;
  if (a.status === 1)
    return `Projected root-zone depletion reaches ${pct}% of the allowable limit this window, above the 60% "irrigate soon" line: ${terms}`;
  return `Projected root-zone depletion stays at ${pct}% of the allowable limit this window: ${terms}`;
}

export interface ViewKpis {
  fields: number;
  dominantCropId: number | null;
  shareIrrigateNow: number | null;
  meanGrossMm: number | null;
}

/** KPIs for a set of field ids in one window; demand is averaged over fields that need water. */
export function viewKpis(
  ids: Set<number>,
  fields: FieldCollection,
  state: WindowState | undefined,
): ViewKpis {
  const counts = new Map<number, number>();
  for (const f of fields.features) {
    const p = f.properties;
    if (!ids.has(p.field_id)) continue;
    counts.set(p.crop_id, (counts.get(p.crop_id) ?? 0) + 1);
  }
  let dominantCropId: number | null = null;
  let best = 0;
  for (const [id, n] of counts) {
    if (n > best) {
      best = n;
      dominantCropId = id;
    }
  }
  let cropped = 0;
  let need = 0;
  let grossSum = 0;
  let grossN = 0;
  if (state) {
    for (let i = 0; i < state.field_ids.length; i++) {
      const id = state.field_ids[i];
      if (id == null || !ids.has(id)) continue;
      const s = state.status[i] ?? -1;
      if (s < 0) continue;
      cropped++;
      if (s >= 1) need++;
      const g = state.irrigation_gross_mm[i] ?? 0;
      if (g > 0) {
        grossSum += g;
        grossN++;
      }
    }
  }
  return {
    fields: ids.size,
    dominantCropId,
    shareIrrigateNow: state && cropped > 0 ? need / cropped : state ? 0 : null,
    meanGrossMm: state ? (grossN > 0 ? grossSum / grossN : 0) : null,
  };
}

export const isFallow = (cropId: number) => cropId === FALLOW_ID;

export interface FieldFilters {
  crops: number[];
  regions: string[];
  zones: string[];
  minConfidence: number;
  showUncertain: boolean;
}

/** Same rule as the map layer filter, for counting and tables. */
export function passesFilters(p: FieldProperties, f: FieldFilters) {
  if (f.crops.length && !f.crops.includes(p.crop_id)) return false;
  if (f.regions.length && !f.regions.includes(p.region)) return false;
  if (f.zones.length && !f.zones.includes(p.zone)) return false;
  if (p.confidence < f.minConfidence) return false;
  if (!f.showUncertain && p.uncertain) return false;
  return true;
}
