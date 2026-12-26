// Mock implementation of the CropWater API. Loaded only when VITE_API_BASE_URL is not set.
import { ZONES } from "../constants";
import type { CropWaterApi } from "../api";
import type { PipelineRun, PipelineStatus, Summary, ZoneAggregate, ZonesSummary } from "../types";
import {
  BOUNDS,
  DAY,
  SEASONS,
  TOTAL_WINDOWS,
  buildMeta,
  canalsGeoJson,
  cloudChance,
  mulberry32,
  pipelineClock,
  seasonData,
  seasonStartMs,
} from "./generate";
import { MODEL_CARD } from "./model-card";

const DEFAULT_SEASON = SEASONS[0]!.id;
const delay = <T>(value: T, ms = 140) => new Promise<T>((resolve) => setTimeout(() => resolve(value), ms));
const resolveSeason = (id?: string) => (SEASONS.some((s) => s.id === id) ? (id as string) : DEFAULT_SEASON);

class NotFoundError extends Error {
  status = 404;
}

function statusCounts(data: ReturnType<typeof seasonData>, w: number, keep: (i: number) => boolean) {
  const counts: [number, number, number, number] = [0, 0, 0, 0];
  const st = data.states[w];
  if (!st) return counts;
  st.status.forEach((s, i) => {
    if (keep(i)) counts[(s + 1) as 0 | 1 | 2 | 3]++;
  });
  return counts;
}

export const mockApi: CropWaterApi = {
  getMeta: (season) => delay(buildMeta(resolveSeason(season), Date.now()), 80),

  getFields: (season) => delay(seasonData(resolveSeason(season), Date.now()).fields, 260),

  getCanals: () => delay(canalsGeoJson(), 60),

  getWindowState: (w, season) => {
    const st = seasonData(resolveSeason(season), Date.now()).states[w];
    if (!st) return Promise.reject(new NotFoundError(`Window ${w} has not been processed`));
    return delay(st, 90);
  },

  getField: (id, season) => {
    const d = seasonData(resolveSeason(season), Date.now()).details.get(id);
    if (!d) return Promise.reject(new NotFoundError(`Field ${id} not found`));
    return delay(d, 180);
  },

  getSummary: (params, season) => {
    const data = seasonData(resolveSeason(season), Date.now());
    const feats = data.fields.features;
    const st = data.states[params.window];
    const keep = (i: number) => {
      const p = feats[i]?.properties;
      if (!p) return false;
      if (params.zone && p.zone !== params.zone) return false;
      if (params.crop != null && p.crop_id !== params.crop) return false;
      return true;
    };
    const cropCounts = Array<number>(7).fill(0);
    let fields = 0;
    let area = 0;
    let grossM3 = 0;
    let grossSum = 0;
    let grossN = 0;
    feats.forEach((f, i) => {
      if (!keep(i)) return;
      fields++;
      area += f.properties.area_m2;
      cropCounts[f.properties.crop_id] = (cropCounts[f.properties.crop_id] ?? 0) + 1;
      const g = st?.irrigation_gross_mm[i] ?? 0;
      if (g > 0) {
        grossSum += g;
        grossN++;
        grossM3 += (g / 1000) * f.properties.area_m2;
      }
    });
    const sc = statusCounts(data, params.window, keep);
    const cropped = sc[1] + sc[2] + sc[3];
    const best = Math.max(...cropCounts);
    const summary: Summary = {
      window: params.window,
      fields,
      area_ha: area / 10_000,
      dominant_crop_id: fields > 0 ? cropCounts.indexOf(best) : null,
      share_irrigate_now: cropped > 0 ? (sc[2] + sc[3]) / cropped : 0,
      share_urgent: cropped > 0 ? sc[3] / cropped : 0,
      mean_gross_mm: grossN > 0 ? grossSum / grossN : 0,
      total_gross_m3: grossM3,
      crop_counts: cropCounts,
      status_counts: sc,
      urgent_share_series: data.states.map((_, w) => {
        const c = statusCounts(data, w, keep);
        return fields > 0 ? c[3] / fields : 0;
      }),
    };
    return delay(summary);
  },

  getZonesSummary: (window, season) => {
    const data = seasonData(resolveSeason(season), Date.now());
    const feats = data.fields.features;
    const demand = (w: number, zone: string) => {
      const st = data.states[w];
      let m3 = 0;
      let mmSum = 0;
      let n = 0;
      feats.forEach((f, i) => {
        if (f.properties.zone !== zone) return;
        const g = st?.irrigation_gross_mm[i] ?? 0;
        if (g > 0) {
          m3 += (g / 1000) * f.properties.area_m2;
          mmSum += g;
          n++;
        }
      });
      return { m3, mm: n > 0 ? mmSum / n : 0 };
    };
    const zones: ZoneAggregate[] = ZONES.map((z) => {
      const cropCounts = Array<number>(7).fill(0);
      let fields = 0;
      let area = 0;
      feats.forEach((f) => {
        if (f.properties.zone !== z.id) return;
        fields++;
        area += f.properties.area_m2;
        cropCounts[f.properties.crop_id] = (cropCounts[f.properties.crop_id] ?? 0) + 1;
      });
      const dm = demand(window, z.id);
      return {
        zone: z.id,
        fields,
        area_ha: area / 10_000,
        crop_counts: cropCounts,
        status_counts: statusCounts(data, window, (i) => feats[i]?.properties.zone === z.id),
        gross_mm: dm.mm,
        gross_m3: dm.m3,
      };
    });
    const result: ZonesSummary = {
      window,
      zones,
      series: data.states.map((_, w) => {
        const c = statusCounts(data, w, () => true);
        const total = Math.max(1, feats.length);
        return {
          window: w,
          demand_m3: ZONES.map((z) => Math.round(demand(w, z.id).m3)),
          status_share: [c[0] / total, c[1] / total, c[2] / total, c[3] / total],
        };
      }),
    };
    return delay(result, 200);
  },

  getPipelineStatus: () => {
    const now = Date.now();
    const clock = pipelineClock(now);
    const start = seasonStartMs("rabi-2026-27");
    const r = mulberry32(77);
    const fieldCount = seasonData("rabi-2026-27", now).fields.features.length;
    const runs: PipelineRun[] = [];
    for (let w = 0; w < clock.processed; w++) {
      const startedAt = start + (w * 8 + 9) * DAY + 3 * 3_600_000 + Math.round(r() * 40) * 60_000;
      const gap = Math.min(0.9, cloudChance(w) * (0.7 + r() * 0.7));
      if (w === 4)
        runs.push({
          id: `run-${w}-a`,
          window: w,
          started_at: new Date(startedAt - 5 * 3_600_000).toISOString(),
          status: "failed",
          duration_s: 412,
          fields_processed: 0,
          cloud_gap_share: 0,
        });
      runs.push({
        id: `run-${w}`,
        window: w,
        started_at: new Date(startedAt).toISOString(),
        status: gap > 0.45 ? "partial" : "success",
        duration_s: Math.round(2300 + r() * 1500),
        fields_processed: fieldCount,
        cloud_gap_share: Math.round(gap * 1000) / 1000,
      });
    }
    runs.reverse();
    const cols = 8;
    const rows = 6;
    const latencies = [
      { source: "Sentinel-2", latency_days: 4, expected_days: 5 },
      { source: "Sentinel-1", latency_days: 3, expected_days: 6 },
      { source: "CHIRPS", latency_days: 2, expected_days: 5 },
      { source: "ERA5-Land", latency_days: 6, expected_days: 7 },
    ].map((l) => ({ ...l, last_acquisition: new Date(now - l.latency_days * DAY).toISOString() }));
    const status: PipelineStatus = {
      health: "healthy",
      health_message: "All sources are within their expected latency and the last run completed.",
      last_successful_run: new Date(clock.lastRun).toISOString(),
      next_scheduled_run: new Date(clock.nextRun).toISOString(),
      windows_processed: clock.processed,
      windows_total: TOTAL_WINDOWS,
      latencies,
      runs,
      coverage: {
        cols,
        rows,
        windows: Array.from({ length: clock.processed }, (_, w) => {
          const base = 1 - cloudChance(w);
          const phase = r() * 6;
          const cells = Array.from({ length: cols * rows }, (_, i) => {
            const x = i % cols;
            const y = Math.floor(i / cols);
            const v = base + 0.22 * Math.sin(x * 0.7 + phase) * Math.cos(y * 0.9 + phase) + (r() - 0.5) * 0.08;
            return Math.round(Math.min(1, Math.max(0, v)) * 100) / 100;
          });
          return {
            window: w,
            optical_share: Math.round((cells.reduce((a, b) => a + b, 0) / cells.length) * 100) / 100,
            cells,
          };
        }),
      },
    };
    return delay(status, 220);
  },

  getModelCard: () => delay(MODEL_CARD, 120),
};

export { BOUNDS };
