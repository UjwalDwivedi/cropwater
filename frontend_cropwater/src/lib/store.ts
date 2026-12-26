// UI state shared across pages (season, layer, window, selection, filters).
import { create } from "zustand";
import type { LayerId } from "./constants";

export type Basemap = "map" | "satellite";

export interface Filters {
  /** empty = all */
  crops: number[];
  regions: string[];
  zones: string[];
  minConfidence: number;
  showUncertain: boolean;
}

export const DEFAULT_FILTERS: Filters = {
  crops: [],
  regions: [],
  zones: [],
  minConfidence: 0,
  showUncertain: true,
};

interface UiState {
  /** undefined until the default season is known from /api/meta */
  season: string | undefined;
  layer: LayerId;
  /** undefined = default window of the season */
  window: number | undefined;
  playing: boolean;
  speed: number;
  selectedField: number | undefined;
  basemap: Basemap;
  showBoundaries: boolean;
  showCanal: boolean;
  filters: Filters;
  set: (patch: Partial<Omit<UiState, "set" | "setFilters" | "resetFilters">>) => void;
  setFilters: (patch: Partial<Filters>) => void;
  resetFilters: () => void;
}

export const useUi = create<UiState>((set) => ({
  season: undefined,
  layer: "crop",
  window: undefined,
  playing: false,
  speed: 1,
  selectedField: undefined,
  basemap: "map",
  showBoundaries: true,
  showCanal: true,
  filters: DEFAULT_FILTERS,
  set: (patch) => set(patch),
  setFilters: (patch) => set((s) => ({ filters: { ...s.filters, ...patch } })),
  resetFilters: () => set({ filters: DEFAULT_FILTERS }),
}));

export function activeFilterCount(f: Filters) {
  return (
    (f.crops.length ? 1 : 0) +
    (f.regions.length ? 1 : 0) +
    (f.zones.length ? 1 : 0) +
    (f.minConfidence > 0 ? 1 : 0) +
    (f.showUncertain ? 0 : 1)
  );
}

/** Default window: the peak of the season when available, else the latest processed window. */
export function defaultWindow(windowCount: number) {
  return Math.max(0, Math.min(16, windowCount - 1));
}
