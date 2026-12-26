// Editable content for the Methodology and Validation page.
// Every number shown on that page comes from this file: change it here, nowhere else.

export interface Metric {
  value: number;
  /** 95% confidence interval [low, high] */
  ci: [number, number];
}

export interface ValidationRow {
  test: string;
  detail: string;
  accuracy: Metric;
  macroF1: Metric;
}

export const CLASSIFIER_VALIDATION: { season: string; ciNote: string; rows: ValidationRow[] } = {
  season: "Rabi 2021-22",
  ciNote: "Intervals are 95% bootstrap confidence intervals over fields.",
  rows: [
    {
      test: "Spatial cross-validation",
      detail: "Folds are spatial blocks, so neighbouring fields never sit on both sides of a split.",
      accuracy: { value: 0.72, ci: [0.69, 0.75] },
      macroF1: { value: 0.55, ci: [0.51, 0.59] },
    },
    {
      test: "Held-out blocks",
      detail: "Blocks set aside before training and never seen by the model.",
      accuracy: { value: 0.675, ci: [0.63, 0.72] },
      macroF1: { value: 0.51, ci: [0.46, 0.56] },
    },
    {
      test: "Held-out region (Rajasthan)",
      detail: "A whole region the model was not trained on.",
      accuracy: { value: 0.711, ci: [0.67, 0.75] },
      macroF1: { value: 0.41, ci: [0.36, 0.46] },
    },
  ],
};

export const CALLOUTS: { title: string; body: string }[] = [
  {
    title: "Pulses and Other are not reliably mapped.",
    body: "The model cannot reliably distinguish pulses from wheat and mustard. Both classes carry a low-reliability badge wherever they appear.",
  },
  {
    title: "Confidence is overconfident in regions the model was not trained on.",
    body: "In the held-out region accuracy stays near 0.71 while macro-F1 falls to 0.41: common crops are still found, rarer ones are not, and the reported confidence does not reflect that.",
  },
];

export const COMPONENT_NOTES: { name: string; status: string; body: string }[] = [
  {
    name: "Moisture stress",
    status: "Experimental",
    body: "Experimental relative under-performance index; independent weather validation was weak.",
  },
  {
    name: "Irrigation advisory",
    status: "Plausibility checked",
    body: "FAO-56 water balance with a simulated schedule; validated for plausibility against ERA5 soil moisture and MODIS ET (shape agrees in 2 of 3 regions); not validated against irrigation records.",
  },
];

export const DATA_SOURCES: { name: string; use: string; attribution: string; url: string }[] = [
  {
    name: "Sentinel-2",
    use: "Optical surface reflectance for NDVI, 8-day composites",
    attribution: "Contains modified Copernicus Sentinel data",
    url: "https://sentinels.copernicus.eu/",
  },
  {
    name: "Sentinel-1",
    use: "Radar VV and VH backscatter, fills optical gaps under cloud",
    attribution: "Contains modified Copernicus Sentinel data",
    url: "https://sentinels.copernicus.eu/",
  },
  {
    name: "CHIRPS",
    use: "Rainfall per window",
    attribution: "Climate Hazards Center, UC Santa Barbara",
    url: "https://www.chc.ucsb.edu/data/chirps",
  },
  {
    name: "ERA5-Land",
    use: "Reference evapotranspiration and soil moisture",
    attribution: "Copernicus Climate Change Service (C3S)",
    url: "https://cds.climate.copernicus.eu/",
  },
  {
    name: "OpenStreetMap",
    use: "Canal lines for the near, mid, far and outside distance bands",
    attribution: "© OpenStreetMap contributors",
    url: "https://www.openstreetmap.org/copyright",
  },
  {
    name: "Esri World Imagery",
    use: "Optional satellite basemap",
    attribution: "Imagery © Esri, Maxar, Earthstar Geographics",
    url: "https://www.esri.com/",
  },
];

export const LIMITATIONS: string[] = [
  "Only surveyed fields are mapped. Volumes and shares describe those fields, not the whole command area.",
  "Canal zones are distance bands from OpenStreetMap canal lines, not an official command-area layer.",
  "Pulses and Other are not reliably mapped, and fields below 0.7 confidence are shown as uncertain, never with a hard label.",
  "Confidence is overconfident outside the training regions.",
  "The live season has no ground truth, so its accuracy is unverified.",
  "The moisture stress index is experimental and relative: it flags under-performance, not a measured water deficit.",
  "Irrigation events are simulated by the water balance. They are guidance for planning, not a record of actual irrigation.",
  "Under persistent cloud, NDVI is filled from radar and is less certain.",
  "Research prototype, not for insurance or compliance decisions.",
];

export interface PipelineStep {
  id: string;
  title: string;
  kind: "Input" | "Processing" | "Output";
  summary: string;
  detail: string;
  produces: string;
  caveat?: string;
}

export const PIPELINE: PipelineStep[] = [
  {
    id: "sentinel",
    title: "Sentinel-1 and Sentinel-2",
    kind: "Input",
    summary: "Radar and optical imagery",
    detail: "Sentinel-2 gives surface reflectance for NDVI. Sentinel-1 gives VV and VH radar backscatter, which sees through cloud.",
    produces: "8-day composites per field",
    caveat: "Optical data is missing under cloud; those windows are filled from radar.",
  },
  {
    id: "weather",
    title: "CHIRPS and ERA5-Land",
    kind: "Input",
    summary: "Rain and evaporative demand",
    detail: "CHIRPS provides rainfall. ERA5-Land provides reference evapotranspiration and soil moisture.",
    produces: "Rain and ET0 in mm per window",
    caveat: "Both are coarse grids, so every field in a region shares the same weather.",
  },
  {
    id: "cube",
    title: "Data cube",
    kind: "Processing",
    summary: "25 eight-day windows per season",
    detail: "All inputs are aligned to field polygons and to 25 eight-day windows per rabi season. NDVI is smoothed and gaps are flagged.",
    produces: "One time series per field",
  },
  {
    id: "classifier",
    title: "Crop classifier",
    kind: "Processing",
    summary: "7 classes with a confidence",
    detail: "Predicts Wheat, Fallow, Mustard, Maize, Pulses, Sugarcane or Other from the season's time series, with a probability per class.",
    produces: "Crop, confidence and class probabilities",
    caveat: "Pulses and Other are not reliably mapped. Below 0.7 confidence the app shows the two most likely crops.",
  },
  {
    id: "stages",
    title: "Growth stages",
    kind: "Processing",
    summary: "Sowing, peak and harvest",
    detail: "Sowing, peak and harvest windows are read from the smoothed NDVI curve and turned into initial, development, mid-season and late-season stages.",
    produces: "Stage per window and a crop calendar",
    caveat: "Flat or noisy curves give an unreliable calendar, which is flagged on the field.",
  },
  {
    id: "stress",
    title: "Stress index",
    kind: "Processing",
    summary: "Relative under-performance, 0 to 1",
    detail: "Compares a field's greenness with what is expected for its crop and stage, and classes the gap as none, mild, moderate or severe.",
    produces: "Stress index and class per window",
    caveat: "Experimental. Independent weather validation was weak.",
  },
  {
    id: "balance",
    title: "FAO-56 water balance",
    kind: "Processing",
    summary: "Root-zone depletion",
    detail: "A single crop coefficient water balance: ETc from ET0 and the stage's Kc, minus effective rain, tracked as depletion of the root zone with a simulated irrigation schedule.",
    produces: "Depletion ratio, net and gross irrigation",
    caveat: "The schedule is simulated; it is not a record of actual irrigation.",
  },
  {
    id: "advisory",
    title: "Advisory",
    kind: "Output",
    summary: "No irrigation, soon or urgent",
    detail: "Depletion at 60% of the allowable limit raises \"irrigate soon\"; at 100% it raises \"irrigate urgently\". Each advice comes with the numbers behind it.",
    produces: "Status per field and window",
    caveat: "Checked for plausibility only, not against irrigation records.",
  },
];
