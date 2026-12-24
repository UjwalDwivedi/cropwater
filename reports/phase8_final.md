# Phase 8: final evaluation on the frozen test sets

**Protocol.** The ensemble below was fixed before any test field was scored (config `final:`): TempCNN, TempCNN moddrop, Fusion moddrop, 5 seeds each, probabilities averaged, trained on all 3244 pool fields (never on test fields; normalisation statistics also from the pool). 
The comparison model is XGBoost with the same class weighting and seeds. Intervals are 95% from a paired block bootstrap (2000 resamples of 10 km blocks). macro-F1 is taken over the classes that occur in each test set. 
"solid classes" = Wheat, Fallow, Mustard, Maize, Sugarcane (those present). **These test sets are scored once; nothing may be tuned on these numbers.**

Phase 4 cross-validation of the same ensemble on the pool: macro-F1 0.551, accuracy 0.718.

## Test set 1: held-out spatial blocks (584 fields)

| model | accuracy | macro-F1 | macro-F1 solid classes |
|---|---|---|---|
| majority class | 0.394 [0.321, 0.461] | 0.081 [0.069, 0.090] | 0.113 [0.097, 0.126] |
| region prior | 0.582 [0.518, 0.661] | 0.268 [0.231, 0.301] | 0.375 [0.323, 0.422] |
| XGBoost (fair ref.) | 0.716 [0.658, 0.772] | 0.504 [0.431, 0.552] | 0.672 [0.584, 0.729] |
| FINAL ensemble | 0.675 [0.618, 0.728] | 0.509 [0.437, 0.563] | 0.632 [0.561, 0.684] |

Paired block-bootstrap differences (95% interval):
|  | macro-F1 | macro-F1 solid classes |
|---|---|---|
| ensemble minus XGBoost (fair ref.) | +0.006 [-0.035, +0.043] | -0.038 [-0.069, -0.006] |
| ensemble minus region prior | +0.234 [+0.168, +0.297] | +0.251 [+0.185, +0.313] |

Per-class F1 (support = fields of that class in this test set):
| class | support | FINAL ensemble | XGBoost (fair ref.) | region prior | note |
|---|---|---|---|---|---|
| Wheat | 230 | 0.809 | 0.810 | 0.676 |  |
| Fallow | 169 | 0.729 | 0.781 | 0.726 |  |
| Mustard | 83 | 0.500 | 0.491 | 0.000 |  |
| Maize | 41 | 0.607 | 0.707 | 0.473 |  |
| Pulses | 16 | 0.250 | 0.000 | 0.000 | noisy (<30 fields) |
| Sugarcane | 23 | 0.517 | 0.571 | 0.000 | noisy (<30 fields) |
| Other | 22 | 0.154 | 0.167 | 0.000 | noisy (<30 fields) |

Optical removed at inference: macro-F1 0.471 (with optical 0.509). Calibration: ECE 0.052.

Abstention (ensemble confidence): conf>=0.5: keeps 79% at 76.8% accuracy; conf>=0.7: keeps 58% at 84.8% accuracy; conf>=0.9: keeps 15% at 97.7% accuracy
| class | n | kept@0.5 | recall_kept@0.5 | kept@0.7 | recall_kept@0.7 | kept@0.9 | recall_kept@0.9 |
|---|---|---|---|---|---|---|---|
| Wheat | 230 | 0.843 | 0.887 | 0.700 | 0.919 | 0.174 | 0.975 |
| Fallow | 169 | 0.828 | 0.786 | 0.615 | 0.856 | 0.195 | 0.970 |
| Mustard | 83 | 0.639 | 0.547 | 0.277 | 0.522 | 0.024 | 1.000 |
| Maize | 41 | 0.927 | 0.684 | 0.683 | 0.821 | 0.195 | 1.000 |
| Pulses | 16 | 0.375 | 0.333 | 0.062 | 0.000 | 0.000 | - |
| Sugarcane | 23 | 0.652 | 0.867 | 0.565 | 0.846 | 0.043 | 1.000 |
| Other | 22 | 0.727 | 0.188 | 0.273 | 0.333 | 0.091 | 1.000 |

## Test set 2: held-out region (830 fields; classes absent there count as errors if predicted)

| model | accuracy | macro-F1 | macro-F1 solid classes |
|---|---|---|---|
| majority class | 0.418 [0.368, 0.468] | 0.118 [0.108, 0.127] | 0.197 [0.179, 0.212] |
| region prior | 0.418 [0.368, 0.468] | 0.118 [0.108, 0.127] | 0.197 [0.179, 0.212] |
| XGBoost (fair ref.) | 0.670 [0.629, 0.709] | 0.349 [0.311, 0.388] | 0.582 [0.518, 0.646] |
| FINAL ensemble | 0.711 [0.678, 0.746] | 0.414 [0.367, 0.458] | 0.626 [0.562, 0.683] |

Paired block-bootstrap differences (95% interval):
|  | macro-F1 | macro-F1 solid classes |
|---|---|---|
| ensemble minus XGBoost (fair ref.) | +0.065 [+0.033, +0.095] | +0.043 [+0.004, +0.084] |
| ensemble minus region prior | +0.296 [+0.248, +0.340] | +0.428 [+0.365, +0.487] |

Per-class F1 (support = fields of that class in this test set):
| class | support | FINAL ensemble | XGBoost (fair ref.) | region prior | note |
|---|---|---|---|---|---|
| Wheat | 347 | 0.798 | 0.736 | 0.590 |  |
| Fallow | 23 | 0.253 | 0.278 | 0.000 | noisy (<30 fields) |
| Mustard | 360 | 0.827 | 0.733 | 0.000 |  |
| Pulses | 56 | 0.000 | 0.000 | 0.000 |  |
| Other | 44 | 0.194 | 0.000 | 0.000 |  |

Optical removed at inference: macro-F1 0.340 (with optical 0.414). Calibration: ECE 0.125.

Abstention (ensemble confidence): conf>=0.5: keeps 63% at 86.7% accuracy; conf>=0.7: keeps 40% at 91.5% accuracy; conf>=0.9: keeps 6% at 96.1% accuracy
| class | n | kept@0.5 | recall_kept@0.5 | kept@0.7 | recall_kept@0.7 | kept@0.9 | recall_kept@0.9 |
|---|---|---|---|---|---|---|---|
| Wheat | 347 | 0.692 | 0.933 | 0.386 | 0.940 | 0.035 | 0.833 |
| Fallow | 23 | 0.565 | 0.538 | 0.261 | 0.667 | 0.000 | - |
| Mustard | 360 | 0.703 | 0.889 | 0.511 | 0.935 | 0.108 | 1.000 |
| Pulses | 56 | 0.161 | 0.000 | 0.036 | 0.000 | 0.000 | - |
| Other | 44 | 0.250 | 0.000 | 0.091 | 0.000 | 0.000 | - |

Figures: figures/phase8_confusion.png. Predictions for all 6044 fields: data/processed/final_predictions.parquet (`in_training` marks fields the model was fitted on: their predictions are not held-out).
