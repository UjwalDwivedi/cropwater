# Phase 3 baselines: 5-fold spatial CV on the pool (3244 labelled fields)

Test sets untouched. Buffer 1.0 km, blocks 10 km. 
macro-F1 is the headline metric (classes are imbalanced). fold_std = spread over the 5 folds; seed_std = spread over LSTM seeds.

## All models
| model | accuracy | balanced_acc | macro_F1 | fold_std | seed_std | vs_region_prior |
|---|---|---|---|---|---|---|
| LSTM fused (masked) | 0.698 | 0.557 | 0.529 | 0.051 | 0.002 | 0.232 |
| LSTM fused (interp) | 0.698 | 0.546 | 0.523 | 0.051 | 0.008 | 0.226 |
| XGB fused | 0.723 | 0.514 | 0.499 | 0.036 | - | 0.202 |
| XGB fused sqrt3 | 0.726 | 0.500 | 0.491 | 0.037 | 0.003 | 0.195 |
| XGB optical | 0.703 | 0.501 | 0.490 | 0.028 | - | 0.193 |
| RF fused | 0.725 | 0.494 | 0.488 | 0.023 | - | 0.192 |
| RF optical | 0.699 | 0.470 | 0.463 | 0.021 | - | 0.166 |
| XGB sar | 0.684 | 0.462 | 0.455 | 0.035 | - | 0.159 |
| RF sar | 0.691 | 0.445 | 0.440 | 0.029 | - | 0.144 |
| region prior | 0.628 | 0.365 | 0.297 | - | - | 0.000 |
| majority class | 0.395 | 0.143 | 0.081 | - | - | -0.216 |
## Per-class F1 (top models + region prior)
| class | n_fields | LSTM fused (masked) | LSTM fused (interp) | XGB fused | XGB fused sqrt3 | region prior |
|---|---|---|---|---|---|---|
| Wheat | 1282 | 0.842 | 0.847 | 0.849 | 0.843 | 0.728 |
| Fallow | 924 | 0.739 | 0.734 | 0.762 | 0.766 | 0.751 |
| Mustard | 460 | 0.513 | 0.532 | 0.552 | 0.551 | 0.000 |
| Maize | 233 | 0.754 | 0.712 | 0.755 | 0.771 | 0.597 |
| Pulses | 90 | 0.076 | 0.111 | 0.048 | 0.018 | 0.000 |
| Sugarcane | 129 | 0.528 | 0.500 | 0.489 | 0.450 | 0.000 |
| Other | 126 | 0.249 | 0.221 | 0.037 | 0.041 | 0.000 |
## Per region: best model (LSTM fused (masked)) vs region prior
| region | n | best_acc | best_macroF1 | prior_acc | prior_macroF1 |
|---|---|---|---|---|---|
| 0 | 2064 | 0.670 | 0.413 | 0.590 | 0.106 |
| 1 | 663 | 0.852 | 0.233 | 0.899 | 0.189 |
| 3 | 517 | 0.613 | 0.441 | 0.433 | 0.101 |
## Ablation: which sensor carries the signal (macro-F1)
| model | optical | sar | fused |
|---|---|---|---|
| RF | 0.463 | 0.440 | 0.488 |
| XGB | 0.490 | 0.455 | 0.499 |
## Missing-data shortcut check (LSTM)
masked minus interpolated macro-F1 = +0.006. A clearly positive gap means the model profits from WHICH windows are missing (a region fingerprint), not from crop signal.

## Top features: RF fused
|  | importance |
|---|---|
| EVI_t21 | 0.0156 |
| NDWI_t21 | 0.0149 |
| EVI_t22 | 0.0137 |
| EVI_t17 | 0.0131 |
| NDVI_t02 | 0.0120 |
| B11_t20 | 0.0117 |
| NDVI_t17 | 0.0114 |
| NDWI_t22 | 0.0113 |
| ndvi_late | 0.0112 |
| NDWI_t20 | 0.0107 |
| EVI_t20 | 0.0106 |
| NDVI_t18 | 0.0105 |
## Top features: XGB fused
|  | importance |
|---|---|
| ndvi_peak_win | 0.0354 |
| NDWI_t21 | 0.0294 |
| EVI_t22 | 0.0186 |
| EVI_t21 | 0.0179 |
| NDVI_t17 | 0.0164 |
| NDVI_t02 | 0.0158 |
| ndvi_late | 0.0157 |
| NDWI_t17 | 0.0153 |
| NDWI_t18 | 0.0145 |
| B11_t20 | 0.0130 |
| EVI_t17 | 0.0129 |
| NDVI_t03 | 0.0117 |
Figures: figures/phase3_models.png, figures/phase3_confusion.png
