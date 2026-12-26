// Colour scales and labels for map layers. Data colours are fixed by the product spec
// (colour-blind-safe) and are used both in MapLibre paint and in chart/legend swatches.
import type { ClassDef, ZoneDef } from "./types";

export type LayerId = "crop" | "stage" | "stress" | "advisory";

export const LAYERS: { id: LayerId; label: string; short: string; hint: string }[] = [
  { id: "crop", label: "Crop type", short: "Crop", hint: "Predicted crop for the season" },
  { id: "stage", label: "Growth stage", short: "Stage", hint: "Crop growth stage in the selected window" },
  {
    id: "stress",
    label: "Moisture stress",
    short: "Stress",
    hint: "Experimental relative under-performance index. Weather validation was weak.",
  },
  { id: "advisory", label: "Irrigation advisory", short: "Advisory", hint: "FAO-56 water balance, simulated schedule" },
];

export const CROP_CLASSES: ClassDef[] = [
  { id: 0, name: "Wheat", color: "#d9a441" },
  { id: 1, name: "Fallow", color: "#b8b8b8" },
  { id: 2, name: "Mustard", color: "#f2e04d" },
  { id: 3, name: "Maize", color: "#6bbf59" },
  { id: 4, name: "Pulses", color: "#8e6bbf" },
  { id: 5, name: "Sugarcane", color: "#2f9e8f" },
  { id: 6, name: "Other", color: "#d96c6c" },
];

export const FALLOW_ID = 1;
/** Classes the model cannot map reliably. */
export const LOW_RELIABILITY_CLASS_IDS = [4, 6];
export const LOW_RELIABILITY_TOOLTIP =
  "The model cannot reliably distinguish pulses from wheat and mustard.";

export const STAGES: ClassDef[] = [
  { id: 0, name: "Off-season", color: "#e5e5e5" },
  { id: 1, name: "Initial", color: "#c7e9c0" },
  { id: 2, name: "Development", color: "#74c476" },
  { id: 3, name: "Mid-season", color: "#238b45" },
  { id: 4, name: "Late-season", color: "#e6a23c" },
];

export const NO_DATA_COLOR = "#cbd5e1";

export const STRESS_CLASSES: ClassDef[] = [
  { id: 0, name: "None", color: "#fef3c7" },
  { id: 1, name: "Mild", color: "#fdba74" },
  { id: 2, name: "Moderate", color: "#f97316" },
  { id: 3, name: "Severe", color: "#b91c1c" },
];
export const STRESS_NA = { id: -1, name: "No data / not applicable", color: NO_DATA_COLOR };
/** Upper bounds of the stress classes on the 0 to 1 index. */
export const STRESS_BREAKS = [0.25, 0.5, 0.75, 1];

export const STATUS_CLASSES: ClassDef[] = [
  { id: 0, name: "No irrigation needed", color: "#9ecae1" },
  { id: 1, name: "Irrigate soon", color: "#fdae6b" },
  { id: 2, name: "Irrigate urgently", color: "#de2d26" },
];
export const STATUS_NONE = { id: -1, name: "No crop", color: "#e5e5e5" };

export const ZONES: (ZoneDef & { range: string; color: string })[] = [
  { id: "near", name: "Near", range: "0–1 km", color: "#0f766e" },
  { id: "mid", name: "Mid", range: "1–3 km", color: "#14b8a6" },
  { id: "far", name: "Far", range: "3–5 km", color: "#d97706" },
  { id: "outside", name: "Outside", range: ">5 km", color: "#64748b" },
];

export const UNCERTAIN_THRESHOLD = 0.7;
export const DEPLETION_SOON = 0.6;
export const DEPLETION_URGENT = 1.0;

export function statusDef(status: number) {
  return STATUS_CLASSES.find((s) => s.id === status) ?? STATUS_NONE;
}
export function stressDef(cls: number) {
  return STRESS_CLASSES.find((s) => s.id === cls) ?? STRESS_NA;
}
export function stageDef(stage: number, stages: ClassDef[] = STAGES) {
  return stages.find((s) => s.id === stage) ?? { id: -1, name: "Unknown", color: NO_DATA_COLOR };
}
export function zoneDef(id: string) {
  return ZONES.find((z) => z.id === id) ?? { id, name: id, range: "", color: "#64748b" };
}
