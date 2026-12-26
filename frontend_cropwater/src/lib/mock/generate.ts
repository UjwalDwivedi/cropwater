// Deterministic mock data for CropWater. Everything is generated from seeded random numbers,
// so the same field always gets the same crop, calendar and time series.
import { CROP_CLASSES, STAGES, STRESS_BREAKS, ZONES } from "../constants";
import { statusFromDepletion } from "../derive";
import type {
  CanalCollection,
  FieldCollection,
  FieldDetail,
  FieldProperties,
  Meta,
  Season,
  WindowDef,
  WindowState,
} from "../types";

export const SEASONS: Season[] = [
  { id: "rabi-2021-22", name: "Rabi 2021-22", validated: true },
  { id: "rabi-2026-27", name: "Rabi 2026-27", validated: false },
];
const SEASON_START: Record<string, string> = {
  "rabi-2021-22": "2021-10-15",
  "rabi-2026-27": "2026-10-15",
};
export const TOTAL_WINDOWS = 25;
export const BOUNDS: [number, number, number, number] = [82.17, 27.14, 82.48, 27.41];
const DAY = 86_400_000;
const M_PER_DEG_LAT = 110_950;
const M_PER_DEG_LON = 98_950;
const IRRIGATION_EFFICIENCY = 0.6;

function mulberry32(seed: number) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
type Rng = () => number;
const between = (r: Rng, a: number, b: number) => a + (b - a) * r();
const gauss = (r: Rng) => (r() + r() + r() + r() - 2) * 0.87;
const clamp = (v: number, a: number, b: number) => Math.min(b, Math.max(a, v));
const round = (v: number, d = 3) => {
  const k = 10 ** d;
  return Math.round(v * k) / k;
};
const smooth = (x: number) => {
  const t = clamp(x, 0, 1);
  return t * t * (3 - 2 * t);
};
const isoDay = (ms: number) => new Date(ms).toISOString().slice(0, 10);

export function seasonStartMs(seasonId: string) {
  return new Date(`${SEASON_START[seasonId] ?? SEASON_START["rabi-2021-22"]}T00:00:00Z`).getTime();
}

/** The live season only exposes windows the pipeline has already processed. */
export function liveWindowCount(nowMs: number) {
  const days = (nowMs - seasonStartMs("rabi-2026-27")) / DAY;
  return clamp(Math.floor((days - 2) / 8), 3, TOTAL_WINDOWS);
}

export function windowsFor(seasonId: string, count: number): WindowDef[] {
  const start = seasonStartMs(seasonId);
  return Array.from({ length: count }, (_, i) => ({
    index: i,
    start: isoDay(start + i * 8 * DAY),
    end: isoDay(start + (i * 8 + 7) * DAY),
  }));
}

// ---------- geometry ----------
type XY = [number, number];
const toLonLat = (x: number, y: number): XY => [
  round(BOUNDS[0] + x / M_PER_DEG_LON, 6),
  round(BOUNDS[1] + y / M_PER_DEG_LAT, 6),
];
const WIDTH_M = (BOUNDS[2] - BOUNDS[0]) * M_PER_DEG_LON;
const HEIGHT_M = (BOUNDS[3] - BOUNDS[1]) * M_PER_DEG_LAT;

function canalPointM(t: number): XY {
  const x = -1500 + t * (WIDTH_M + 3000);
  const y = HEIGHT_M * (0.8 - 0.58 * t) + 1500 * Math.sin(t * Math.PI * 2.6) + 700 * Math.sin(t * 17);
  return [x, y];
}
const CANAL_M: XY[] = Array.from({ length: 61 }, (_, i) => canalPointM(i / 60));

function distToCanal(p: XY) {
  let best = Infinity;
  for (let i = 0; i < CANAL_M.length - 1; i++) {
    const a = CANAL_M[i]!;
    const b = CANAL_M[i + 1]!;
    const dx = b[0] - a[0];
    const dy = b[1] - a[1];
    const t = clamp(((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy), 0, 1);
    const d = Math.hypot(p[0] - (a[0] + t * dx), p[1] - (a[1] + t * dy));
    if (d < best) best = d;
  }
  return best;
}
function zoneFor(distM: number) {
  if (distM <= 1000) return "near";
  if (distM <= 3000) return "mid";
  if (distM <= 5000) return "far";
  return "outside";
}
function regionFor(p: XY) {
  if (p[0] < WIDTH_M * 0.34) return "Balrampur";
  if (p[1] > HEIGHT_M * 0.52) return "Tulsipur";
  return "Utraula";
}

interface Parcel {
  id: number;
  ring: XY[];
  centroid: XY;
  area: number;
  zone: string;
  region: string;
  cluster: number;
}

let parcelCache: Parcel[] | undefined;
function parcels(): Parcel[] {
  if (parcelCache) return parcelCache;
  const r = mulberry32(20211015);
  const targets = [
    ...Array<[number, number]>(6).fill([150, 650]),
    ...Array<[number, number]>(6).fill([1700, 2500]),
    ...Array<[number, number]>(4).fill([3700, 4500]),
    ...Array<[number, number]>(4).fill([6200, 10500]),
  ];
  const centres: XY[] = [];
  const out: Parcel[] = [];
  let id = 1001;
  targets.forEach((band, cluster) => {
    let centre: XY = [WIDTH_M / 2, HEIGHT_M / 2];
    for (let attempt = 0; attempt < 400; attempt++) {
      const t = between(r, 0.08, 0.92);
      const a = canalPointM(t - 0.01);
      const b = canalPointM(t + 0.01);
      const len = Math.hypot(b[0] - a[0], b[1] - a[1]);
      const side = r() < 0.5 ? -1 : 1;
      const d = between(r, band[0], band[1]) * side;
      const mid = canalPointM(t);
      const c: XY = [mid[0] - ((b[1] - a[1]) / len) * d, mid[1] + ((b[0] - a[0]) / len) * d];
      const inside = c[0] > 1300 && c[0] < WIDTH_M - 1300 && c[1] > 1300 && c[1] < HEIGHT_M - 1300;
      const bandOk = Math.abs(distToCanal(c) - Math.abs(d)) < 250;
      const apart = centres.every((o) => Math.hypot(o[0] - c[0], o[1] - c[1]) > 2400);
      if (inside && bandOk && apart) {
        centre = c;
        break;
      }
    }
    centres.push(centre);
    const cols = 5;
    const rows = 4;
    const cw = between(r, 200, 270);
    const ch = between(r, 170, 240);
    const angle = between(r, 0, Math.PI);
    const cos = Math.cos(angle);
    const sin = Math.sin(angle);
    const verts: XY[][] = [];
    for (let j = 0; j <= rows; j++) {
      const row: XY[] = [];
      for (let i = 0; i <= cols; i++) {
        const lx = (i - cols / 2) * cw + gauss(r) * cw * 0.09;
        const ly = (j - rows / 2) * ch + gauss(r) * ch * 0.09;
        row.push([centre[0] + lx * cos - ly * sin, centre[1] + lx * sin + ly * cos]);
      }
      verts.push(row);
    }
    for (let j = 0; j < rows; j++) {
      for (let i = 0; i < cols; i++) {
        const q: XY[] = [verts[j]![i]!, verts[j]![i + 1]!, verts[j + 1]![i + 1]!, verts[j + 1]![i]!];
        let area = 0;
        let cx = 0;
        let cy = 0;
        q.forEach((p, k) => {
          const n = q[(k + 1) % 4]!;
          area += p[0] * n[1] - n[0] * p[1];
          cx += p[0] / 4;
          cy += p[1] / 4;
        });
        const centroid: XY = [cx, cy];
        out.push({
          id: id++,
          ring: q,
          centroid,
          area: Math.abs(area) / 2,
          zone: zoneFor(distToCanal(centroid)),
          region: regionFor(centroid),
          cluster,
        });
      }
    }
  });
  parcelCache = out;
  return out;
}

export function canalsGeoJson(): CanalCollection {
  return {
    type: "FeatureCollection",
    features: [
      {
        type: "Feature",
        properties: { name: "Main canal (OpenStreetMap)" },
        geometry: { type: "LineString", coordinates: CANAL_M.map((p) => toLonLat(p[0], p[1])) },
      },
    ],
  };
}

// ---------- crops, weather, water balance ----------
const CROP_SHARE: [number, number][] = [
  [0, 0.55],
  [2, 0.2],
  [1, 0.12],
  [5, 0.08],
  [3, 0.02],
  [4, 0.02],
  [6, 0.01],
];
const KC_MID = [1.15, 0, 1.1, 1.2, 1.05, 1.25, 1.0];
const NDVI_PEAK = [0.84, 0.2, 0.76, 0.82, 0.68, 0.8, 0.62];
const CONFUSED_WITH = [2, 6, 0, 5, 0, 3, 0];
const ET0_KNOTS: XY[] = [
  [0, 3.6],
  [4, 2.6],
  [8, 1.7],
  [11, 1.6],
  [14, 2.4],
  [18, 4.0],
  [21, 5.4],
  [24, 6.4],
];
function et0Daily(w: number) {
  for (let i = 0; i < ET0_KNOTS.length - 1; i++) {
    const a = ET0_KNOTS[i]!;
    const b = ET0_KNOTS[i + 1]!;
    if (w <= b[0]) return a[1] + ((b[1] - a[1]) * (w - a[0])) / (b[0] - a[0]);
  }
  return 6.4;
}
const cloudChance = (w: number) => (w >= 8 && w <= 13 ? 0.42 : w <= 1 ? 0.2 : 0.09);

interface SeasonData {
  windows: WindowDef[];
  fields: FieldCollection;
  details: Map<number, FieldDetail>;
  states: WindowState[];
}

const seasonCache = new Map<string, SeasonData>();

export function seasonData(seasonId: string, nowMs: number): SeasonData {
  const live = seasonId === "rabi-2026-27";
  const count = live ? liveWindowCount(nowMs) : TOTAL_WINDOWS;
  const key = `${seasonId}:${count}`;
  const cached = seasonCache.get(key);
  if (cached) return cached;

  const r = mulberry32(live ? 20261015 : 20211016);
  // Regional weather: rain is rare in rabi; a couple of winter western disturbances.
  const regions = ["Balrampur", "Tulsipur", "Utraula"];
  const weather = new Map<string, { rain: number[]; et0: number[] }>();
  const rainWindows = live ? [1, 9, 13, 19] : [0, 10, 12, 18];
  const rainDepth = live ? [9, 11, 16, 6] : [6, 14, 8, 5];
  for (const region of regions) {
    const rain = Array<number>(TOTAL_WINDOWS).fill(0);
    rainWindows.forEach((w, i) => {
      rain[w] = round(Math.max(0, (rainDepth[i] ?? 0) * between(r, 0.6, 1.3)), 1);
    });
    for (let w = 0; w < TOTAL_WINDOWS; w++) if (rain[w] === 0 && r() < 0.12) rain[w] = round(between(r, 0.2, 2.5), 1);
    const et0 = Array.from({ length: TOTAL_WINDOWS }, (_, w) => round(et0Daily(w) * 8 * between(r, 0.96, 1.04), 1));
    weather.set(region, { rain, et0 });
  }
  const heldOutClusters = new Set([3, 8, 13, 17]);

  const features: FieldCollection["features"] = [];
  const details = new Map<number, FieldDetail>();
  for (const p of parcels()) {
    // crop
    let u = r();
    let cropId = 0;
    for (const [id, share] of CROP_SHARE) {
      if (u < share) {
        cropId = id;
        break;
      }
      u -= share;
    }
    const lowClass = cropId === 4 || cropId === 6;
    let confidence = lowClass
      ? between(r, 0.38, 0.68)
      : r() < 0.2
        ? between(r, 0.45, 0.69)
        : between(r, 0.74, 0.98);
    if (live) confidence = clamp(confidence * between(r, 0.78, 0.97), 0.34, 0.95);
    if (cropId === 1 && !live) confidence = Math.max(confidence, between(r, 0.72, 0.95));
    confidence = round(confidence, 3);
    const probs = Array<number>(7).fill(0);
    const second = CONFUSED_WITH[cropId] ?? 0;
    const rest = 1 - confidence;
    const secondShare = Math.min(confidence - 0.01, rest * between(r, 0.55, 0.8));
    probs[cropId] = confidence;
    probs[second] = secondShare;
    const others = probs.map((_, i) => i).filter((i) => i !== cropId && i !== second);
    const weights = others.map(() => r() + 0.05);
    const wSum = weights.reduce((a, b) => a + b, 0);
    others.forEach((i, k) => {
      probs[i] = ((rest - secondShare) * (weights[k] ?? 0)) / wSum;
    });

    // calendar
    const jitter = () => Math.round(gauss(r) * 0.9);
    let sow: number | null = null;
    let peak: number | null = null;
    let harvest: number | null = null;
    if (cropId === 0) [sow, peak, harvest] = [4 + jitter(), 16 + jitter(), 22 + (r() < 0.5 ? 1 : 0)];
    else if (cropId === 2) [sow, peak, harvest] = [1 + (r() < 0.5 ? 1 : 0), 13 + jitter(), 19 + (r() < 0.5 ? 1 : 0)];
    else if (cropId === 3) [sow, peak, harvest] = [3 + jitter(), 14 + jitter(), 21 + (r() < 0.5 ? 1 : 0)];
    else if (cropId === 4) [sow, peak, harvest] = [3 + jitter(), 14 + jitter(), 20 + (r() < 0.5 ? 1 : 0)];
    else if (cropId === 5) [sow, peak, harvest] = [0, 6 + jitter(), 15 + Math.round(between(r, -2, 3))];
    else if (cropId === 6) [sow, peak, harvest] = [2 + jitter(), 12 + jitter(), 18 + (r() < 0.5 ? 2 : 0)];
    if (sow != null) sow = clamp(sow, 0, 8);
    const calendarReliable = cropId === 1 ? false : cropId === 5 ? r() < 0.35 : r() > 0.07;

    // stress propensity: tail-end fields under-perform more often
    const zoneBoost = p.zone === "outside" ? 0.22 : p.zone === "far" ? 0.12 : 0;
    const propensity = clamp(Math.pow(r(), 2.2) * 0.9 + zoneBoost * r() * 1.6, 0, 1);
    const soil = between(r, 0.8, 1.25);
    const wx = weather.get(p.region) ?? { rain: [], et0: [] };
    const kcMid = KC_MID[cropId] ?? 1;
    const ndviPeak = (NDVI_PEAK[cropId] ?? 0.7) * (1 - 0.3 * propensity) * between(r, 0.95, 1.04);
    let depletion = between(r, 4, 26);

    const d: FieldDetail = {
      field_id: p.id,
      area_m2: Math.round(p.area),
      region: p.region,
      zone: p.zone,
      crop: CROP_CLASSES.find((c) => c.id === cropId)?.name ?? "Other",
      crop_id: cropId,
      confidence,
      probs: probs.map((v) => round(v, 3)),
      in_training: live ? false : !heldOutClusters.has(p.cluster),
      sow_window: sow,
      peak_window: peak,
      harvest_window: harvest,
      calendar_reliable: calendarReliable,
      uncertain: confidence < 0.7,
      ndvi_obs: [],
      ndvi_smooth: [],
      vv_db: [],
      vh_db: [],
      rain_mm: [],
      eff_rain_mm: [],
      et0_mm: [],
      kc: [],
      etc_mm: [],
      depletion_ratio: [],
      irrigation_net_mm: [],
      irrigation_gross_mm: [],
      stage: [],
      stress: [],
      stress_class: [],
      status: [],
      optical_observed: [],
    };

    for (let w = 0; w < count; w++) {
      let s = 0; // canopy development 0..1
      let stage = 0;
      if (sow != null && peak != null && harvest != null && w >= sow && w <= harvest) {
        s = w <= peak ? smooth((w - sow + 0.6) / (peak - sow + 0.6)) : 1 - 0.8 * smooth((w - peak - 1) / (harvest - peak - 1));
        if (cropId === 5 && w <= peak) s = 0.75 + 0.25 * s; // standing cane at season start
        const span = peak - sow;
        if (w < sow + Math.max(1, Math.round(span * 0.2))) stage = 1;
        else if (w < peak - 2) stage = 2;
        else if (w <= peak + 2) stage = 3;
        else stage = 4;
        if (cropId === 5 && w <= peak + 2) stage = 3;
      }
      const hasCrop = stage > 0;
      const ndvi = clamp(0.17 + (ndviPeak - 0.17) * s + gauss(r) * 0.008, 0.08, 0.95);
      const optical = r() > cloudChance(w);
      const rain = wx.rain[w] ?? 0;
      const effRain = rain < 5 ? 0 : round(rain * 0.8, 1);
      const et0 = wx.et0[w] ?? 0;
      const kc = hasCrop ? 0.35 + (kcMid - 0.35) * s : 0;
      const etc = round(kc * et0, 1);
      const rootFrac = hasCrop && peak != null && sow != null ? (w >= peak ? 1 : smooth((w - sow + 1) / (peak - sow + 1))) : 0;
      const raw = 0.55 * (45 + 65 * rootFrac) * soil;
      let ratio = 0;
      let net = 0;
      let status = -1;
      if (hasCrop) {
        depletion = Math.max(0, depletion + etc - effRain);
        ratio = depletion / raw;
        const ripening = harvest != null && w >= harvest - 1;
        status = statusFromDepletion(ripening ? Math.min(ratio, 0.55) : ratio, true);
        if (ripening) ratio = Math.min(ratio, 0.55);
        if (status === 2) {
          net = round(depletion, 1);
          depletion = 0;
        }
      } else {
        depletion = between(r, 4, 20);
      }
      const bump = hasCrop ? 0.35 + 0.65 * s : 0;
      const stress = hasCrop ? clamp(propensity * bump + gauss(r) * 0.05 + (ratio > 0.9 ? 0.05 : 0), 0, 1) : 0;
      const stressClass = hasCrop ? STRESS_BREAKS.findIndex((b) => stress <= b) : -1;

      d.ndvi_smooth.push(round(ndvi));
      d.ndvi_obs.push(optical ? round(clamp(ndvi + gauss(r) * 0.035, 0.05, 0.98)) : null);
      d.optical_observed.push(optical);
      d.vv_db.push(round(-9.4 - 2.6 * s + gauss(r) * 0.6, 2));
      d.vh_db.push(round(-18.6 + 3.8 * s + gauss(r) * 0.7, 2));
      d.rain_mm.push(rain);
      d.eff_rain_mm.push(effRain);
      d.et0_mm.push(et0);
      d.kc.push(round(kc, 2));
      d.etc_mm.push(etc);
      d.depletion_ratio.push(round(ratio));
      d.irrigation_net_mm.push(net);
      d.irrigation_gross_mm.push(round(net / IRRIGATION_EFFICIENCY, 1));
      d.stage.push(stage);
      d.stress.push(round(stress));
      d.stress_class.push(stressClass);
      d.status.push(status);
    }
    details.set(p.id, d);

    const props: FieldProperties = {
      field_id: d.field_id,
      area_m2: d.area_m2,
      region: d.region,
      zone: d.zone,
      crop: d.crop,
      crop_id: d.crop_id,
      confidence: d.confidence,
      probs: d.probs,
      in_training: d.in_training,
      sow_window: d.sow_window,
      peak_window: d.peak_window,
      harvest_window: d.harvest_window,
      calendar_reliable: d.calendar_reliable,
      uncertain: d.uncertain,
    };
    const ring = p.ring.map((q) => toLonLat(q[0], q[1]));
    features.push({
      type: "Feature",
      id: p.id,
      properties: props,
      geometry: { type: "Polygon", coordinates: [[...ring, ring[0]!]] },
    });
  }

  const all = [...details.values()];
  const states: WindowState[] = Array.from({ length: count }, (_, w) => ({
    field_ids: all.map((d) => d.field_id),
    stage: all.map((d) => d.stage[w] ?? 0),
    stress_class: all.map((d) => d.stress_class[w] ?? -1),
    stress: all.map((d) => d.stress[w] ?? 0),
    status: all.map((d) => d.status[w] ?? -1),
    irrigation_gross_mm: all.map((d) => d.irrigation_gross_mm[w] ?? 0),
    etc_mm: all.map((d) => d.etc_mm[w] ?? 0),
  }));

  const data: SeasonData = {
    windows: windowsFor(seasonId, count),
    fields: { type: "FeatureCollection", features },
    details,
    states,
  };
  seasonCache.set(key, data);
  return data;
}

export function pipelineClock(nowMs: number) {
  const n = liveWindowCount(nowMs);
  const last = seasonStartMs("rabi-2026-27") + (n * 8 + 2) * DAY + 2 * 3_600_000 + 10 * 60_000;
  return { processed: n, lastRun: last, nextRun: last + 8 * DAY };
}

export function buildMeta(seasonId: string, nowMs: number): Meta {
  const season = SEASONS.find((s) => s.id === seasonId) ?? SEASONS[0]!;
  const clock = pipelineClock(nowMs);
  return {
    season,
    seasons: SEASONS,
    windows: seasonData(season.id, nowMs).windows,
    classes: CROP_CLASSES,
    stages: STAGES,
    bounds: BOUNDS,
    zones: ZONES.map((z) => ({ id: z.id, name: `${z.name} (${z.range})` })),
    model: {
      version: "cw-crop-0.4.2",
      trained_on: "Rabi 2021-22 ground survey, three regions",
      metrics: {
        cv_macro_f1: 0.55,
        cv_accuracy: 0.72,
        heldout_blocks_accuracy: 0.675,
        heldout_blocks_macro_f1: 0.51,
        heldout_region_accuracy: 0.711,
        heldout_region_macro_f1: 0.41,
      },
    },
    last_updated: new Date(clock.lastRun).toISOString(),
    next_update: new Date(clock.nextRun).toISOString(),
  };
}

export { mulberry32, cloudChance, DAY };
