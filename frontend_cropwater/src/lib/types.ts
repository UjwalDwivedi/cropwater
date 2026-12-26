// API contract types for CropWater. The mock and the real client both implement these.
import type { FeatureCollection, Polygon, LineString } from "geojson";

export type SeasonId = string;

export interface Season {
  id: SeasonId;
  name: string;
  validated: boolean;
}

export interface WindowDef {
  index: number;
  /** ISO date (inclusive) */
  start: string;
  /** ISO date (inclusive) */
  end: string;
}

export interface ClassDef {
  id: number;
  name: string;
  color: string;
}

export interface ZoneDef {
  id: string;
  name: string;
}

export interface ModelInfo {
  version: string;
  trained_on: string;
  metrics: Record<string, number>;
}

export interface Meta {
  season: Season;
  seasons: Season[];
  windows: WindowDef[];
  classes: ClassDef[];
  stages: ClassDef[];
  /** [west, south, east, north] */
  bounds: [number, number, number, number];
  zones: ZoneDef[];
  model: ModelInfo;
  last_updated: string;
  next_update: string;
}

export interface FieldProperties {
  field_id: number;
  area_m2: number;
  region: string;
  zone: string;
  crop: string;
  crop_id: number;
  confidence: number;
  probs: number[];
  in_training: boolean;
  sow_window: number | null;
  peak_window: number | null;
  harvest_window: number | null;
  calendar_reliable: boolean;
  uncertain: boolean;
}

export type FieldCollection = FeatureCollection<Polygon, FieldProperties>;
export type CanalCollection = FeatureCollection<LineString, { name: string }>;

/** Parallel arrays, joined client-side by index. status: -1 none, 0 no irrigation, 1 soon, 2 urgent */
export interface WindowState {
  field_ids: number[];
  stage: number[];
  stress_class: number[];
  stress: number[];
  status: number[];
  irrigation_gross_mm: number[];
  etc_mm: number[];
}

export interface FieldDetail extends FieldProperties {
  ndvi_obs: (number | null)[];
  ndvi_smooth: number[];
  vv_db: number[];
  vh_db: number[];
  rain_mm: number[];
  eff_rain_mm: number[];
  et0_mm: number[];
  kc: number[];
  etc_mm: number[];
  depletion_ratio: number[];
  irrigation_net_mm: number[];
  irrigation_gross_mm: number[];
  stage: number[];
  stress: number[];
  stress_class: number[];
  status: number[];
  optical_observed: boolean[];
}

export interface Summary {
  window: number;
  fields: number;
  area_ha: number;
  dominant_crop_id: number | null;
  /** share of cropped fields with status soon or urgent */
  share_irrigate_now: number;
  share_urgent: number;
  mean_gross_mm: number;
  total_gross_m3: number;
  crop_counts: number[];
  /** [no crop, no irrigation, soon, urgent] */
  status_counts: [number, number, number, number];
  /** share of fields flagged "irrigate urgently", one value per window */
  urgent_share_series: number[];
}

export interface ZoneAggregate {
  zone: string;
  fields: number;
  area_ha: number;
  crop_counts: number[];
  /** [no crop, no irrigation, soon, urgent] */
  status_counts: [number, number, number, number];
  gross_mm: number;
  gross_m3: number;
}

export interface ZonesSummary {
  window: number;
  zones: ZoneAggregate[];
  series: {
    window: number;
    /** gross demand in m3, one value per zone in the order of `zones` */
    demand_m3: number[];
    /** share of fields: [no crop, no irrigation, soon, urgent] */
    status_share: [number, number, number, number];
  }[];
}

export type RunStatus = "success" | "partial" | "failed";

export interface PipelineRun {
  id: string;
  window: number;
  started_at: string;
  status: RunStatus;
  duration_s: number;
  fields_processed: number;
  cloud_gap_share: number;
}

export interface PipelineStatus {
  health: "healthy" | "degraded" | "down";
  health_message: string;
  last_successful_run: string;
  next_scheduled_run: string;
  windows_processed: number;
  windows_total: number;
  latencies: { source: string; latency_days: number; expected_days: number; last_acquisition: string }[];
  runs: PipelineRun[];
  /** optical coverage per window on a coarse grid over the bounds (row-major, north to south) */
  coverage: { cols: number; rows: number; windows: { window: number; optical_share: number; cells: number[] }[] };
}

export interface SummaryParams {
  window: number;
  zone?: string;
  crop?: number;
}
