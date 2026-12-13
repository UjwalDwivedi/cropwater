# CropWater

Deep learning on Sentinel-1 and Sentinel-2 satellite time series to map crop type,
detect growth-stage-aware moisture stress, and produce 8-day irrigation advisories
for canal command areas in India. Personal project, work in progress.

## Goal
1. **Crop type**: classify fields (wheat, mustard, maize, sugarcane, pulses, fallow, other)
   from multi-temporal optical and SAR features.
2. **Moisture stress**: detect stress per growth stage, with no stress labels, by measuring
   deviation from the expected behaviour of a healthy crop.
3. **Irrigation advisory**: estimate weekly crop water deficit (FAO-56 ETc against rainfall
   and soil moisture) and present it as a map for canal managers.
4. **Live demo**: a hosted web map where anyone can pick a date and click a field.

## Design choices
- **Field-level labels from AgriFieldNet** (northern India, rabi season) instead of weak labels.
- **Honest validation**: spatial block splits, never random pixels; a held-out region test.
- **Class imbalance is regional** (for example maize is mostly in Bihar, fallow in Odisha),
  so models never see latitude or longitude.
- **Optical + SAR fusion** with missing-data masks, so the model copes with cloud gaps.
- **Free data only**: Google Earth Engine, CHIRPS, ERA5-Land, MODIS.

## Status
| Phase | Status |
|---|---|
| 0. Scope, labels, pilot area, GEE access | Done |
| 1. Data pipeline (Earth Engine time series) | Next |
| 2-3. Splits and baselines | Planned |
| 4. Deep crop classifier | Planned |
| 5-7. Phenology, stress, irrigation advisory | Planned |
| 8-10. Evaluation, deployment, MLOps | Planned |

No model results yet. Numbers will be added here as they are produced.

## Phase 0 facts
- 7,081 fields (5,551 labelled), 6,044 usable after a 5 m inner buffer.
- 7 classes after merging rare crops: Wheat, Fallow, Mustard, Maize, Pulses, Sugarcane, Other.
- Pilot area: about 30 x 30 km in Uttar Pradesh with mapped canals.

## Run Phase 0
```bash
pip install -r requirements.txt && pip install -e .
pytest -q
bash scripts/00_download_labels.sh
python scripts/01_build_fields.py
python scripts/02_audit_labels.py
python scripts/03_select_aoi.py
python scripts/04_command_area.py
python scripts/00_check_gee.py --project YOUR_GCP_PROJECT
python scripts/05_check_phase0.py
```
Settings live in `configs/project.yaml`.

## Data and attribution
Labels: AgriFieldNet Competition Dataset, Radiant Earth Foundation & IDinsight (2022),
Version 1.0, Radiant MLHub, https://doi.org/10.34911/rdnt.wu92p1. Check the dataset page
for its license terms. Satellite data: Copernicus Sentinel-1 and Sentinel-2 via Google Earth Engine.
