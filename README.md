# CropWater

Deep learning on Sentinel-1 and Sentinel-2 satellite time series to map crop type, detect
growth-stage-aware moisture stress, and produce 8-day irrigation advisories for canal command
areas in India. Personal project, work in progress. **The test sets are still untouched**: every
number below is a development cross-validation score, not a final result.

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
| 4 | Deep models, self-supervised pretraining, ensembles, calibration | Done |
| 5-7 | Growth stages, moisture stress, irrigation advisory | Next |
| 8-10 | Final one-time test evaluation, hosted app, MLOps | Planned |

## Data
- **Labels**: AgriFieldNet Competition Dataset (Radiant Earth Foundation & IDinsight, 2022, v1.0,
  https://doi.org/10.34911/rdnt.wu92p1). Field-level crop labels from Uttar Pradesh, Bihar, Odisha
  and Rajasthan, rabi season. 7,081 fields (5,551 labelled, 1,530 unlabelled); 6,044 usable after a
  5 m inner buffer; 4,729 usable labelled fields.
- **Imagery**: Sentinel-2 L2A and Sentinel-1 GRD from Google Earth Engine.
- **Weather**: CHIRPS and ERA5-Land (ET0 by FAO-56 Penman-Monteith, checked against the FAO worked example).
- **Season**: rabi 2021-22, 15 Oct 2021 to 2 May 2022, 25 windows of 8 days. The label year is not
  stated in the dataset; a probe over three candidate years favoured 2021-22 (macro-F1 0.725 vs
  0.656 and 0.652). That is evidence, not proof.

Classes (usable labelled fields): Wheat 1,879, Fallow 1,152, Mustard 915, Maize 275, Other 192,
Pulses 162 (lentil + green pea + gram merged), Sugarcane 154. Rare crops are merged into Other.

## What each phase produced
**Phase 0**: label audit, class list, four geographic regions (Uttar Pradesh, Odisha, Rajasthan,
Bihar), a ~30 x 30 km pilot area in Uttar Pradesh with mapped canals, canal-distance zones from OpenStreetMap.

**Phase 1**: a cube of 6,044 fields x 25 windows x 17 channels (10 Sentinel-2 bands, NDVI, EVI, NDWI,
NDVI spread, VV, VH, VH-VV) plus 7 weather channels. Optical data is observed in 79.5% of
field-windows, radar in 99.9%. Winter fog leaves almost no usable optical pixels in Uttar Pradesh
for several windows, so radar carries the model there. A cleaning step masks fog and cloud that
slipped through the cloud mask (1.79% of optical observations). Missing values stay missing.

**Phase 2**: frozen splits (SHA-256 checked by the tests):
| Role | Fields |
|---|---|
| Pool (5 spatial CV folds) | 3,244 |
| test_spatial (15% of 10 km blocks) | 584 |
| test_region (Rajasthan held out entirely) | 830 |
| Dropped by 1 km buffer | 71 |
| Unlabelled, usable for pretraining | 976 |

Whole 10 km blocks never cross a split; no training field lies within 1 km of a held-out field.

**Phase 3**: Random Forest, XGBoost and a bidirectional LSTM with 5-fold spatial CV, an optical /
radar / fused ablation, and a check that models do not exploit which windows are missing (negligible).

**Phase 4**: TempCNN, a two-branch optical/radar fusion network, and a Transformer (with and without
masked-window self-supervised pretraining), trained with temporal-shift, cloud-dropout and
modality-dropout augmentation; ensembles; paired block-bootstrap significance tests;
calibration; confidence-based abstention.

## Results (5-fold spatial CV on the pool, 3,244 fields)
| Model | macro-F1 | accuracy | macro-F1 with optical removed |
|---|---|---|---|
| Majority class | 0.081 | 0.395 | - |
| Region prior (commonest crop per region) | 0.297 | 0.628 | - |
| Random Forest (fused) | 0.488 | 0.725 | - |
| XGBoost (fused) | 0.499 | 0.723 | - |
| LSTM (fused) | 0.523 | 0.698 | - |
| TempCNN | 0.541 | 0.705 | 0.199 |
| TempCNN + modality dropout | 0.533 | 0.711 | 0.479 |
| **Fusion network + modality dropout** | **0.541** | 0.710 | **0.480** |
| Transformer | 0.533 | 0.695 | 0.214 |
| Transformer + self-supervised pretraining | 0.534 | 0.695 | 0.161 |
| Ensemble of top three deep models | 0.546 | 0.714 | - |

What the results say:
- Every learned model clearly beats the region prior, so they learn crop signal, not just region.
- All deep models beat XGBoost on macro-F1 (paired block bootstrap: intervals exclude zero), but the
  gain comes mostly from rare classes (Pulses F1 0.05 to 0.12, Other 0.04 to 0.22, Sugarcane 0.49 to 0.56).
  Overall accuracy is similar or slightly lower, and on the five well-supported classes the models
  are close to a tie.
- **Modality dropout makes the model robust to missing optical data**: with optical removed at inference,
  macro-F1 falls by 0.05-0.06 instead of 0.32-0.37, at no cost with full data.
- **Self-supervised pretraining gave no gain**, and the Transformer is no better than the simpler TempCNN.
- Hiding the first five windows (pre-season) changed macro-F1 by +0.003 (noise): no pre-season shortcut.
- Confidences are already well calibrated (ECE about 0.03); temperature scaling did not help.
- Abstention: predictions with confidence >= 0.7 cover 57% of fields at 86% accuracy; >= 0.8 covers 42% at 88%.
- Per-class F1 (ensemble): Wheat 0.85, Fallow 0.76, Maize 0.75, Sugarcane 0.55, Mustard 0.55-0.57,
  Other 0.22, Pulses 0.12.

## Known limitations
- Overall spatial-CV accuracy is about 72%, well below the >85% target in the original problem statement.
  Accuracy reaches the mid-80s only on the confident subset, which skews toward easy classes.
- Pulses and Other are essentially not learned (Pulses is confused with mustard and wheat; half of Other
  is predicted as fallow). The app should show these as "uncertain".
- Labels cover a single season. A held-out region (Rajasthan) will test transfer; there is no second labelled year.
- Class and region are entangled (maize mostly Bihar, fallow mostly Odisha), so models never use
  coordinates, weather, field area or missing-data counts as inputs.
- Fallow in Uttar Pradesh follows crop-like curves, probably late-sown crops or label noise.
- Ensembles choose their members using the same CV scores, so their numbers are slightly optimistic.

## Repository layout
```
configs/project.yaml     all decisions (season, thresholds, splits, model settings)
scripts/                 00-05 Phase 0, 10-16 Phase 1, 17 Phase 2, 20 Phase 3, 21-22 Phase 4
src/cropwater/           labels, gee, processing, cleaning, splits, features, models,
                         seqmodels (TempCNN/Fusion/Transformer), calibration, evaluation
tests/                   unit tests on synthetic data + checks on the real data
splits/                  frozen split file and its SHA-256
reports/                 audits, QA, baseline and Phase 4 summaries, figures
data/                    not in git (regenerated by the scripts)
```

## Run it
```bash
pip install -r requirements.txt && pip install -e .
pytest -q                                   # real-data tests run once the cube exists
bash scripts/00_download_labels.sh          # AgriFieldNet labels (~0.3 GB)
python scripts/01_build_fields.py && python scripts/02_audit_labels.py
python scripts/03_select_aoi.py && python scripts/04_command_area.py
python scripts/00_check_gee.py --project YOUR_GCP_PROJECT   # needs Earth Engine (non-commercial)
python scripts/05_check_phase0.py
python scripts/10_season_probe.py
python scripts/11_extract_fields.py         # ~15 min, resumable
python scripts/12_extract_weather.py
python scripts/13_assemble_cube.py
python scripts/14_qa_report.py && python scripts/15_diagnose_cube.py
python scripts/16_clean_cube.py
python scripts/17_make_splits.py            # freezes the splits
pytest tests/test_real_data.py -v
python scripts/20_run_baselines.py --only RF,XGB --device cuda
python scripts/20_run_baselines.py --only LSTM --device cuda
python scripts/21_train_deep.py --device cuda               # ~16 min on an RTX 3050 laptop GPU
python scripts/22_compare_and_calibrate.py
```
Use `--device cpu` without a GPU. Settings live in `configs/project.yaml`. Earth Engine terms for a
public app must be checked before launch.

## Attribution
Labels: Radiant Earth Foundation & IDinsight (2022); check the dataset page for its license.
Satellite data: contains modified Copernicus Sentinel data, via Google Earth Engine.
Rainfall: CHIRPS. Weather reanalysis: ERA5-Land (Copernicus Climate Change Service).