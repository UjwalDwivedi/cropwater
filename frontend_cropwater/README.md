# CropWater — Satellite Crop & Irrigation Intelligence

A map-first geospatial research prototype for crop mapping, growth-stage tracking, experimental moisture-stress flags, and simulated irrigation advisories for canal command areas.

## Static demo configuration

The default hosted/demo path uses the local CropWater sample-data client and the **Rabi 2021–22 validated season**. It makes no Google Earth Engine calls and requires no backend at runtime. The season picker is restricted to this static demo season. The UI reads pre-computed JSON snapshots from `public/data/cropwater/rabi-2021-22/` (400 fields, 25 windows, per-field time series and aggregates). The generator in `src/lib/mock/` is retained as an offline reproducibility source only; it is not imported by the default runtime client. These sample results are not a production data feed.

To use a FastAPI backend in a separate deployment, set `VITE_API_BASE_URL` at build time. When that variable is set, the typed client (`src/lib/api.ts`) uses the real API endpoints instead of loading the local mock.

## Frontend pages

- `/` — Map Explorer with field polygons, crop/stage/stress/advisory layers, filters, season timeline, KPI strip, canal bands, and field detail drawer.
- `/field/:id` — Deep-linkable field profile and time-series charts.
- `/command-area` — Canal-distance zone summaries, demand/status charts, fields table, CSV and GeoJSON exports.
- `/methodology` — Processing pipeline, validation metrics with 95% intervals, model card, source attribution and limitations.
- `/status` — Pipeline snapshot, source latency, and run history (sample/demo values).

## Run locally

Requires Node.js 22+ and npm.

```bash
npm install
npm run dev
```

Production build and checks:

```bash
npm run build
npm run test
npm run lint
```

## Notes

- This is a research prototype, not for insurance or compliance decisions.
- Irrigation schedule events are simulated guidance, not records of actual irrigation.
- Canal zones are OpenStreetMap canal-distance bands, not official command-area boundaries.
- Data attribution: Copernicus Sentinel, CHIRPS, ERA5-Land, OpenStreetMap, and Esri World Imagery.
