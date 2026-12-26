// Stable React Query keys and options. Window state is cached per season and window.
import { queryOptions } from "@tanstack/react-query";
import { api } from "./api";
import type { SummaryParams } from "./types";

const STATIC = { staleTime: Infinity, gcTime: Infinity } as const;
const FRESH = { staleTime: 5 * 60_000 } as const;

export const metaQuery = (season?: string) =>
  queryOptions({ queryKey: ["meta", season ?? "default"], queryFn: () => api.getMeta(season), ...FRESH });

export const fieldsQuery = (season: string) =>
  queryOptions({ queryKey: ["fields", season], queryFn: () => api.getFields(season), ...STATIC });

export const canalsQuery = () =>
  queryOptions({ queryKey: ["canals"], queryFn: () => api.getCanals(), ...STATIC });

export const windowStateQuery = (season: string, window: number) =>
  queryOptions({
    queryKey: ["windowState", season, window],
    queryFn: () => api.getWindowState(window, season),
    ...STATIC,
  });

export const fieldQuery = (season: string, id: number) =>
  queryOptions({ queryKey: ["field", season, id], queryFn: () => api.getField(id, season), ...FRESH });

export const summaryQuery = (season: string, params: SummaryParams) =>
  queryOptions({
    queryKey: ["summary", season, params.window, params.zone ?? null, params.crop ?? null],
    queryFn: () => api.getSummary(params, season),
    ...FRESH,
  });

export const zonesSummaryQuery = (season: string, window: number) =>
  queryOptions({
    queryKey: ["zonesSummary", season, window],
    queryFn: () => api.getZonesSummary(window, season),
    ...FRESH,
  });

export const pipelineStatusQuery = () =>
  queryOptions({ queryKey: ["pipelineStatus"], queryFn: () => api.getPipelineStatus(), staleTime: 60_000 });

export const modelCardQuery = () =>
  queryOptions({ queryKey: ["modelCard"], queryFn: () => api.getModelCard(), ...STATIC });
