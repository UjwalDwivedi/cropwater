# CropWater

Deep learning on Sentinel-1 and Sentinel-2 satellite time series to map crop type, growth stage and
relative crop under-performance, and (next) to produce 8-day irrigation advisories for canal command
areas in India. Personal project, work in progress. **The test sets are still untouched**: every
number below is a development cross-validation score, not a final result.

## Goal
1. **Crop type**: classify fields (wheat, mustard, maize, sugarcane, pulses, fallow, other).
2. **Growth stage and stress**: FAO-56 growth stages per field and window, and a stress index.
3. **Irrigation advisory**: weekly crop water deficit (FAO-56 ETc against rainfall and soil water) as a map for canal managers.
4. **Live demo**: a hosted web map where anyone can pick a date and click a field.

## Status
| Phase | What | Status |
|---|---|---|
| 0 | Scope, labels, pilot area, Earth Engine access | Done |
| 1 | Earth Engine data cube, QA, cleaning | Done |
| 2 | Leak-free splits (frozen) | Done |
| 3 | Baselines: Random Forest, XGBoost, LSTM | Done |
| 4 | Deep models, ensembles, calibration, significance tests | Done |
| 5 | Growth stages (FAO-56) with radar cross-check | Done |
| 6 | Moisture-stress index with weather and cross-sensor validation | Done: validation weak (see below) |
| 7 | Water balance and irrigation advisory | Next |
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
**Phase 0-2**: label audit, four regions (Uttar Pradesh, Odisha, Rajasthan, Bihar), a ~30 x 30 km pilot
area in Uttar Pradesh with mapped canals; a cube of 6,044 fields x 25 windows x 17 channels plus 7
weather channels (optical observed in 79.5% of field-windows, radar in 99.9%; winter fog leaves
almost no usable optical pixels in Uttar Pradesh for several windows, so radar carries the model
there); a cleaning step that masks fog the cloud mask missed (1.79% of optical observations); and
frozen splits (3,244 pool fields in 5 spatial CV folds, 584 spatial test fields, 830 held-out
Rajasthan fields, 71 dropped by a 1 km buffer; whole 10 km blocks never cross a split; SHA-256 checked by tests).

**Phase 3-4**: Random Forest, XGBoost, bidirectional LSTM, TempCNN, a two-branch optical/radar
fusion network, and a Transformer (with and without masked-window self-supervised pretraining);
temporal-shift, cloud-dropout and modality-dropout augmentation; ensembles; paired block-bootstrap
tests on all classes and on the five well-supported classes; per-region, per-class, calibration and
abstention analysis.

**Phase 5**: growth stage per field and window from the NDVI curve (initial, development, mid, late,
off-season), validated against crop calendars and against the radar.

**Phase 6**: a relative stress index (see below).

## Results: crop classification (5-fold spatial CV on the pool, 3,244 fields)
| Model | macro-F1 | 5-class macro-F1* | accuracy |
|---|---|---|---|
| Majority class | 0.081 | - | 0.395 |
| Region prior (commonest crop per region) | 0.297 | 0.415 | 0.628 |
| Random Forest (fused) | 0.488 | 0.669 | 0.725 |
| XGBoost (fused), balanced weights, 1 seed | 0.499 | 0.681 | 0.723 |
| **XGBoost, sqrt class weights, 3 seeds (fair reference)** | 0.491 | 0.676 | 0.726 |
| LSTM (fused, gaps interpolated / masked) | 0.523 / 0.529 | 0.665 / 0.675 | 0.698 |
| TempCNN | 0.541 | 0.687 | 0.705 |
| TempCNN + modality dropout | 0.533 | 0.691 | 0.711 |
| Fusion network + modality dropout | 0.541 | 0.689 | 0.710 |
| Transformer / + self-supervised pretraining | 0.533 / 0.537 | 0.670 / 0.679 | 0.695 / 0.700 |
| **Ensemble of TempCNN, TempCNN+moddrop, Fusion+moddrop (chosen in advance)** | **0.551** | **0.697** | 0.718 |

*5-class = Wheat, Fallow, Mustard, Maize, Sugarcane, the classes with enough fields to score reliably.

What the results say:
- Every learned model clearly beats the region prior, so they learn crop signal, not just region.
- Against the fair XGBoost, **single deep models are clearly better on all-class macro-F1 (+0.04 to +0.05)
  but not on the five solid classes** (e.g. Fusion +0.013, interval -0.003 to 0.030). The gain is in
  rare classes: Pulses F1 0.124 vs 0.018, Other 0.248 vs 0.041, Sugarcane 0.547 vs 0.450.
- **Only the pre-chosen ensemble is clearly better on both**: +0.060 [0.038, 0.080] all-class and
  +0.021 [0.005, 0.036] five-class (paired block bootstrap, 2,000 resamples).
- **Modality dropout makes the model robust to missing optical data**: with optical removed at inference,
  macro-F1 falls by 0.054-0.061 instead of 0.32-0.38 (Fusion 0.541 to 0.480), at no cost with full data.
- Self-supervised pretraining and the Transformer gave no clear gain over the simpler TempCNN.
- Per region (macro-F1, ensemble vs region prior): Uttar Pradesh 0.436 vs 0.106, Bihar 0.438 vs 0.101,
  Odisha 0.233 vs 0.189. **In Odisha accuracy (0.867) is still below the "predict fallow" prior (0.899).**
- Confidences are well calibrated (ECE 0.024; temperature scaling made it worse). Abstention: confidence
  >= 0.7 keeps 59% of fields at 85.8% accuracy, but this is dominated by Wheat and Fallow and is not
  comparable to the problem statement's 85% target.
- **Pulses and Other cannot be rescued by abstention**: even at confidence >= 0.7 only 4% of kept Pulses
  and 11% of kept Other fields are correct. The app should not present them as confident answers.

## Results: growth stages (Phase 5)
- 4,252 fields show a crop cycle, 633 a standing green crop, 1,159 no cycle; 92.5% of calendars are reliable
  (peak actually observed, not interpolated through fog).
- Wheat: sown ~6 Dec, peak 24 Feb, harvest ~5 Apr, median season 136 days. Mustard peaks 31 Jan, about 3.5
  weeks before wheat. Rajasthan wheat is sown earlier (20 Nov) and peaks earlier (8 Feb) than Uttar Pradesh's; Bihar's is later (14 Dec).
- Median wheat stage lengths 32 / 24 / 48 / 24 days (initial / development / mid / late), close to FAO-56 values.
- **Independent radar check** (inside each field's own season): VH and NDVI fall fastest at harvest at about
  the same time (rank correlation 0.31 wheat, 0.73 mustard, 0.34 maize and pulses), lag 0-1 windows; peak
  timing correlates 0.22-0.60. Wheat's peak agreement is the weakest (0.23, VH peaks ~3 windows earlier).
- Sugarcane is mostly not a flat standing crop here (39%): cane is cut in the crushing season, so FAO stages do not apply to it.
- About half of "fallow" fields show a vegetation cycle, with radar agreeing (rho ~0.6): late crops or label noise.
- The harvest proxy (NDVI back near its post-season level) is probably 1-2 windows late.

## Results: moisture stress (Phase 6), and why it is NOT validated as water stress
The index is how far a field's NDVI/NDWI (radar VH where optical is missing) falls short of its healthy
peers: same crop, same region, same time relative to its own NDVI peak (so sowing dates cancel).
There are no stress labels, so it is a **relative under-performance index**, not a measurement of water stress.
- **Radar and optical agree for four crops** (rho 0.29-0.37 for mustard, pulses, sugarcane, maize),
  so it captures real canopy under-performance there; **for wheat the agreement is only 0.07**.
- **Independent weather did not support a water interpretation.** Correlations with soil moisture, rain
  and water demand minus rain are tiny (|rho| mostly 0.02-0.07); only wheat and sugarcane against soil
  moisture have the expected sign with an interval excluding zero (sugarcane -0.157), and six other
  intervals excluding zero have the wrong sign. Rabi crops are largely irrigated and fog confounds both signals.
- Class shares are nearly identical for every crop (about 45% none, 19% severe) because the index is relative.
- Mean stress rises late in the season, probably maturity timing and not water.
- **Decision:** irrigation advice (Phase 7) will rest on the FAO-56 water balance; the stress index
  will only flag fields that look unusually poor.

## Known limitations
- Overall spatial-CV accuracy is about 72%, well below the >85% target in the original problem statement.
- Pulses and Other are essentially not learned; mustard is middling (confused with wheat).
- Labels cover a single season; the held-out region (Rajasthan) tests transfer, but there is no second labelled year.
- Class and region are entangled (maize mostly Bihar, fallow mostly Odisha), so models never use
  coordinates, weather, field area or missing-data counts as inputs.
- Fallow in Uttar Pradesh follows crop-like curves, probably late-sown crops or label noise.
- Growth stages are retrospective (they need the whole season) and not validated against ground data.
- The stress index is a relative index, not validated as water stress (see above).
- The Earth Engine terms for a public app must be checked before launch.

## Repository layout
```
configs/project.yaml     all decisions (season, thresholds, splits, models, phenology, stress)
scripts/                 00-05 Phase 0, 10-16 Phase 1, 17 Phase 2, 20 Phase 3, 21-22 Phase 4, 30 Phase 5, 31 Phase 6
src/cropwater/           labels, gee, processing, cleaning, splits, features, models, seqmodels,
                         calibration, evaluation, phenology, stress
tests/                   unit tests on synthetic data + checks on the real data
splits/                  frozen split file and its SHA-256
reports/                 audits, QA, baseline/Phase 4 summaries, stage and stress reports, figures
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
python scripts/30_growth_stages.py
python scripts/31_moisture_stress.py
```
Use `--device cpu` without a GPU. Settings live in `configs/project.yaml`.

## Attribution
Labels: Radiant Earth Foundation & IDinsight (2022); check the dataset page for its license.
Satellite data: contains modified Copernicus Sentinel data, via Google Earth Engine.
Rainfall: CHIRPS. Weather reanalysis: ERA5-Land (Copernicus Climate Change Service).