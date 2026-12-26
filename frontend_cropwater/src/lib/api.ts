// The single typed API client for CropWater. Every screen reads data through `api`.
//
// - VITE_API_BASE_URL set: requests go to that backend (FastAPI) and no mock code is loaded.
// - VITE_API_BASE_URL unset: bundled static Rabi 2021–22 JSON assets are served from /public/data; no generator or Earth Engine runs at runtime.
//
// Routes follow the contract exactly. Two additions the UI needs:
// - every route accepts an optional `season` query parameter (the season selector);
// - GET /api/canals.geojson returns the canal lines for the canal overlay.
import type {
  CanalCollection,
  FieldCollection,
  FieldDetail,
  Meta,
  PipelineStatus,
  Summary,
  SummaryParams,
  WindowState,
  ZonesSummary,
} from "./types";

export interface CropWaterApi {
  /** GET /api/meta */
  getMeta(season?: string): Promise<Meta>;
  /** GET /api/fields.geojson */
  getFields(season?: string): Promise<FieldCollection>;
  /** GET /api/canals.geojson */
  getCanals(): Promise<CanalCollection>;
  /** GET /api/windows/{w}/state */
  getWindowState(window: number, season?: string): Promise<WindowState>;
  /** GET /api/fields/{id} */
  getField(id: number, season?: string): Promise<FieldDetail>;
  /** GET /api/summary?window=&zone=&crop= */
  getSummary(params: SummaryParams, season?: string): Promise<Summary>;
  /** GET /api/zones/summary?window= */
  getZonesSummary(window: number, season?: string): Promise<ZonesSummary>;
  /** GET /api/pipeline/status */
  getPipelineStatus(): Promise<PipelineStatus>;
  /** GET /api/model-card (markdown) */
  getModelCard(): Promise<string>;
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

const BASE_URL = (import.meta.env["VITE_API_BASE_URL"] as string | undefined)?.replace(/\/+$/, "");
export const USING_STATIC_DEMO = !BASE_URL;

function url(path: string, query: Record<string, string | number | undefined> = {}) {
  const qs = Object.entries(query)
    .filter((e): e is [string, string | number] => e[1] !== undefined && e[1] !== "")
    .map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(String(v))}`)
    .join("&");
  return `${BASE_URL}${path}${qs ? `?${qs}` : ""}`;
}

async function request(input: string) {
  let res: Response;
  try {
    res = await fetch(input, { headers: { Accept: "application/json, text/markdown" } });
  } catch {
    throw new ApiError("The CropWater API could not be reached.", 0);
  }
  if (!res.ok) throw new ApiError(`The CropWater API answered ${res.status} for ${input}`, res.status);
  return res;
}
const json = async <T>(input: string) => (await (await request(input)).json()) as T;

const realApi: CropWaterApi = {
  getMeta: (season) => json(url("/api/meta", { season })),
  getFields: (season) => json(url("/api/fields.geojson", { season })),
  getCanals: () => json(url("/api/canals.geojson")),
  getWindowState: (w, season) => json(url(`/api/windows/${w}/state`, { season })),
  getField: (id, season) => json(url(`/api/fields/${id}`, { season })),
  getSummary: (p, season) => json(url("/api/summary", { window: p.window, zone: p.zone, crop: p.crop, season })),
  getZonesSummary: (w, season) => json(url("/api/zones/summary", { window: w, season })),
  getPipelineStatus: () => json(url("/api/pipeline/status")),
  getModelCard: async () => {
    const res = await request(url("/api/model-card"));
    const text = await res.text();
    try {
      const parsed: unknown = JSON.parse(text);
      if (typeof parsed === "string") return parsed;
      if (parsed && typeof parsed === "object" && "markdown" in parsed) return String(parsed.markdown);
    } catch {
      // plain markdown body
    }
    return text;
  },
};

const STATIC_ROOT = "/data/cropwater/rabi-2021-22";
const staticCache = new Map<string, Promise<unknown>>();
function staticJson<T>(path: string): Promise<T> {
  const cached = staticCache.get(path);
  if (cached) return cached as Promise<T>;
  const load = (async () => {
    let res: Response;
    try { res = await fetch(`${STATIC_ROOT}/${path}`, { headers: { Accept: "application/json" } }); }
    catch { throw new ApiError("The CropWater static demo data could not be reached.", 0); }
    if (!res.ok) throw new ApiError(`Static demo data answered ${res.status} for ${path}`, res.status);
    return (await res.json()) as T;
  })();
  staticCache.set(path, load);
  void load.catch(() => staticCache.delete(path));
  return load;
}
async function staticText(path: string): Promise<string> {
  let res: Response;
  try { res = await fetch(`${STATIC_ROOT}/${path}`, { headers: { Accept: "text/markdown" } }); }
  catch { throw new ApiError("The CropWater static demo data could not be reached.", 0); }
  if (!res.ok) throw new ApiError(`Static demo data answered ${res.status} for ${path}`, res.status);
  return res.text();
}
const staticApi: CropWaterApi = {
  getMeta: async () => staticJson<Meta>("meta.json"),
  getFields: async () => staticJson<FieldCollection>("fields.geojson"),
  getCanals: async () => staticJson<CanalCollection>("canals.geojson"),
  getWindowState: async (w) => staticJson<WindowState>(`windows/${w}.json`),
  getField: async (id) => {
    const all = await staticJson<Record<string, FieldDetail>>("field-details.json");
    const field = all[String(id)];
    if (!field) throw new ApiError(`Field ${id} was not found in the static demo.`, 404);
    return field;
  },
  getSummary: async (p) => {
    if (p.zone === undefined && p.crop === undefined) return staticJson<Summary>(`summaries/${p.window}.json`);
    const [fc, state] = await Promise.all([staticJson<FieldCollection>("fields.geojson"), staticJson<WindowState>(`windows/${p.window}.json`)]);
    const props = new Map(fc.features.map((f) => [f.properties.field_id, f.properties]));
    const keep = (id: number) => { const f = props.get(id); return !!f && (p.zone === undefined || f.zone === p.zone) && (p.crop === undefined || f.crop_id === p.crop); };
    const ids = state.field_ids.filter(keep);
    const cropCounts = Array<number>(7).fill(0);
    const statusCounts: [number, number, number, number] = [0, 0, 0, 0];
    let areaM2 = 0, grossSum = 0, grossN = 0, grossM3 = 0, cropped = 0, need = 0, urgent = 0;
    for (const id of ids) {
      const f = props.get(id)!; const idx = state.field_ids.indexOf(id); const cropId = f.crop_id;
      cropCounts[cropId] = (cropCounts[cropId] ?? 0) + 1; areaM2 += f.area_m2;
      const status = state.status[idx] ?? -1; statusCounts[status < 0 ? 0 : status + 1]++;
      if (status >= 0) { cropped++; if (status >= 1) need++; if (status === 2) urgent++; }
      const g = state.irrigation_gross_mm[idx] ?? 0; if (g > 0) { grossSum += g; grossN++; grossM3 += g / 1000 * f.area_m2; }
    }
    const allWindows = await Promise.all(Array.from({ length: 25 }, (_, w) => staticJson<WindowState>(`windows/${w}.json`)));
    const urgentSeries = allWindows.map((st) => { const n = st.field_ids.reduce((sum, id, i) => sum + (keep(id) && st.status[i] === 2 ? 1 : 0), 0); return ids.length ? n / ids.length : 0; });
    const best = Math.max(...cropCounts);
    return { window: p.window, fields: ids.length, area_ha: areaM2 / 10000, dominant_crop_id: ids.length ? cropCounts.indexOf(best) : null, share_irrigate_now: cropped ? need / cropped : 0, share_urgent: cropped ? urgent / cropped : 0, mean_gross_mm: grossN ? grossSum / grossN : 0, total_gross_m3: grossM3, crop_counts: cropCounts, status_counts: statusCounts, urgent_share_series: urgentSeries };
  },
  getZonesSummary: async (w) => staticJson<ZonesSummary>(`zones/${w}.json`),
  getPipelineStatus: async () => staticJson<PipelineStatus>("pipeline-status.json"),
  getModelCard: async () => staticText("model-card.md"),
};

export const api: CropWaterApi = BASE_URL ? realApi : staticApi;
