# CropWater

Deep learning on Sentinel-1 and Sentinel-2 satellite time series to map crop type, detect
growth-stage-aware moisture stress, and produce 8-day irrigation advisories for canal command
areas in India. Personal project, work in progress. **No test-set results yet** (test sets are frozen
until the final evaluation phase); all numbers below are development cross-validation scores.

## Goal
1. **Crop type**: classify fields (wheat, mustard, maize, sugarcane, pulses, fallow, other).
2. **Moisture stress**: detect stress per growth stage without stress labels, as deviation from the
   expected behaviour of a healthy crop.
3. **Irrigation advisory**: weekly crop water deficit (FAO-56 ETc against rainfall and soil moisture)
   shown as a map for canal managers.
4. **Live demo**: a hosted web map where anyone can pick a date and click a field.

## Status
| Phase | What | Status |
|---|---|---|
| 0 | Scope, labels, pilot area, Earth Engine access | Done |
| 1 | Earth Engine data cube, QA, cleaning | Done |
| 2 | Leak-free splits (frozen) | Done |
| 3 | Baselines: Random Forest, XGBoost, LSTM | Done |
| 4 | Improved deep models, self-supervised pretraining, ensembling | Next |
| 5-7 | Phenology, moisture stress, irrigation advisory | Planned |
| 8-10 | Final evaluation, hosted app, MLOps | Planned |

## Data
- **Labels**: AgriFieldNet Competition Dataset (Radiant Earth Foundation & IDinsight, 2022, v1.0,
  https://doi.org/10.34911/rdnt.wu92p1). Field-level crop labels from Uttar Pradesh, Bihar, Odisha
  and Rajasthan, rabi season. 7,081 fields (5,551 labelled, 1,530 unlabelled); 6,044 usable after a
  5 m inner buffer; 4,729 usable labelled fields.
- **Imagery**: Sentinel-2 L2A and Sentinel-1 GRD from Google Earth Engine.
- **Weather**: CHIRPS and ERA5-Land (ET0 computed with FAO-56 Penman-Monteith, checked against the
  FAO worked example).
- **Season**: rabi 2021-22, 15 Oct 2021 to 2 May 2022, 25 windows of 8 days. The label year is not
  stated in the dataset; a probe over three candidate years favoured 2021-22 (macro-F1 0.725 vs
  0.656 and 0.652), which is evidence, not proof.

Classes (usable labelled fields): Wheat 1,879, Fallow 1,152, Mustard 915, Maize 275, Other 192,
Pulses 162 (lentil + green pea + gram merged), Sugarcane 154. Rare crops are merged into Other.

## What each phase produced
**Phase 0**: label audit, class list, four geographic regions (Uttar Pradesh, Odisha, Rajasthan,
Bihar, identified from coordinates), a ~30 x 30 km pilot area in Uttar Pradesh with mapped
canals, and canal-distance zones from OpenStreetMap.

**Phase 1**: a cube of 6,044 fields x 25 windows x 17 channels (10 Sentinel-2 bands, NDVI, EVI, NDWI,
NDVI spread, VV, VH, VH-VV) plus 7 weather channels. Optical data is observed in 79.5% of
field-windows, radar in 99.9%. Winter fog leaves almost no usable optical pixels in Uttar Pradesh
for several windows (region coverage 71%), so radar carries the model there. A cleaning step masks
fog and cloud that slipped through (1.79% of optical observations) using cell-level median tests.
Missing values stay missing; nothing is silently filled.

**Phase 2**: frozen splits, with SHA-256 checked by the tests:
| Role | Fields |
|---|---|
| Pool (5 spatial CV folds) | 3,244 |
| test_spatial (15% of 10 km blocks) | 584 |
| test_region (Rajasthan held out entirely) | 830 |
| Dropped by 1 km buffer | 71 |
| Unlabelled, usable for pretraining | 976 |

Whole 10 km blocks never cross a split, and no training field lies within 1 km of a held-out field.

## Phase 3 results (5-fold spatial CV on the pool, 3,244 fields)
| Model | macro-F1 | accuracy |
|---|---|---|
| Majority class | 0.081 | 0.395 |
| Region prior (commonest crop per region) | 0.297 | 0.628 |
| Random Forest, fused features | 0.488 | 0.725 |
| XGBoost, fused features | 0.499 | 0.723 |
| LSTM, fused, gaps interpolated | 0.523 | 0.698 |
| LSTM, fused, gaps masked | 0.529 | 0.698 |

Sensor ablation (macro-F1, optical / radar / fused): Random Forest 0.463 / 0.440 / 0.488,
XGBoost 0.490 / 0.455 / 0.499.

What the results say:
- Every model clearly beats the region prior, so they learn crop signal, not just region.
- The missing-data shortcut check is negligible (masked minus interpolated LSTM: +0.006).
- Radar alone is almost as good as optical alone; fusion adds a small gain.
- The LSTM-versus-XGBoost gap (+0.03) is within fold noise. On the five well-supported classes
  they score about the same.
- Wheat, maize, fallow and sugarcane are learned reasonably; mustard is middling (confused with
  wheat); **pulses and "other" are essentially not learned**.
- In Odisha (almost all fallow) no model beats the "predict fallow" prior.

## Known limitations
- Spatial-CV accuracy is about 72%, well below the >85% target in the original problem statement.
- Labels cover a single season. A held-out region (Rajasthan) will test transfer, but there is no
  second labelled year.
- Class and region are entangled (maize mostly Bihar, fallow mostly Odisha), so models never use
  coordinates, weather, field area or missing-data counts as inputs.
- Fallow in Uttar Pradesh follows crop-like curves, probably late-sown crops or label noise.

## Repository layout
```
configs/project.yaml     all decisions (season, thresholds, splits, model settings)
scripts/                 numbered pipeline steps (00-05 Phase 0, 10-16 Phase 1, 17 Phase 2, 20 Phase 3)
src/cropwater/           library code (labels, gee, processing, cleaning, splits, features, models)
tests/                   unit tests on synthetic data + checks on the real data
splits/                  frozen split file and its SHA-256
reports/                 audits, QA, diagnostics, baseline reports and figures
data/                    not in git (regenerated by the scripts)
```

## Run it
```bash
pip install -r requirements.txt && pip install -e .
pytest -q                                          # synthetic-data tests; real-data tests run once the cube exists
bash scripts/00_download_labels.sh                 # AgriFieldNet labels (~0.3 GB)
python scripts/01_build_fields.py                  # label rasters -> field polygons
python scripts/02_audit_labels.py
python scripts/03_select_aoi.py
python scripts/04_command_area.py
python scripts/00_check_gee.py --project YOUR_GCP_PROJECT   # needs Earth Engine (non-commercial)
python scripts/05_check_phase0.py
python scripts/10_season_probe.py                  # which year do the labels match
python scripts/11_extract_fields.py                # ~15 min, resumable
python scripts/12_extract_weather.py
python scripts/13_assemble_cube.py
python scripts/14_qa_report.py
python scripts/15_diagnose_cube.py
python scripts/16_clean_cube.py
python scripts/17_make_splits.py                   # freezes the splits
pytest tests/test_real_data.py -v                  # checks on the real cube and splits
python scripts/20_run_baselines.py --only RF,XGB --device cuda
python scripts/20_run_baselines.py --only LSTM --device cuda    # --device cpu without a GPU
```
Settings live in `configs/project.yaml`. Earth Engine terms for a public app must be checked
before launch.

## Attribution
Labels: Radiant Earth Foundation & IDinsight (2022), check the dataset page for its license.
Satellite data: contains modified Copernicus Sentinel data, via Google Earth Engine.
Rainfall: CHIRPS. Weather reanalysis: ERA5-Land (Copernicus Climate Change Service).