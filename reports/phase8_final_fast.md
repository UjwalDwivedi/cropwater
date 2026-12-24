# Phase 8: final evaluation on the frozen test sets (FAST SMOKE TEST: meaningless numbers)

**Protocol.** The ensemble below was fixed before any test field was scored (config `final:`): TempCNN, TempCNN moddrop, Fusion moddrop, 2 seeds each, probabilities averaged, trained on all 3244 pool fields (never on test fields; normalisation statistics also from the pool). 
The comparison model is XGBoost with the same class weighting and seeds. Intervals are 95% from a paired block bootstrap (100 resamples of 10 km blocks). macro-F1 is taken over the classes that occur in each test set. 
"solid classes" = Wheat, Fallow, Mustard, Maize, Sugarcane (those present). **These test sets are scored once; nothing may be tuned on these numbers.**

Phase 4 cross-validation of the same ensemble on the pool: macro-F1 0.551, accuracy 0.718.

## Test set 1: held-out spatial blocks (584 fields)

| model | accuracy | macro-F1 | macro-F1 solid classes |
|---|---|---|---|
| majority class | 0.394 [0.340, 0.463] | 0.081 [0.072, 0.090] | 0.113 [0.101, 0.127] |
| region prior | 0.582 [0.517, 0.640] | 0.268 [0.232, 0.298] | 0.375 [0.325, 0.417] |
| XGBoost (fair ref.) | 0.719 [0.660, 0.768] | 0.506 [0.425, 0.552] | 0.675 [0.591, 0.714] |
| FINAL ensemble | 0.699 [0.649, 0.754] | 0.511 [0.442, 0.553] | 0.651 [0.581, 0.691] |

Paired block-bootstrap differences (95% interval):
|  | macro-F1 | macro-F1 solid classes |
|---|---|---|
| ensemble minus XGBoost (fair ref.) | +0.008 [-0.039, +0.066] | -0.022 [-0.061, +0.017] |
| ensemble minus region prior | +0.239 [+0.174, +0.292] | +0.270 [+0.214, +0.321] |

Per-class F1 (support = fields of that class in this test set):
| class | support | FINAL ensemble | XGBoost (fair ref.) | region prior | note |
|---|---|---|---|---|---|
| Wheat | 230 | 0.798 | 0.809 | 0.676 |  |
| Fallow | 169 | 0.768 | 0.785 | 0.726 |  |
| Mustard | 83 | 0.518 | 0.500 | 0.000 |  |
| Maize | 41 | 0.719 | 0.732 | 0.473 |  |
| Pulses | 16 | 0.111 | 0.000 | 0.000 | noisy (<30 fields) |
| Sugarcane | 23 | 0.451 | 0.550 | 0.000 | noisy (<30 fields) |
| Other | 22 | 0.214 | 0.167 | 0.000 | noisy (<30 fields) |

Optical removed at inference: macro-F1 0.432 (with optical 0.511). Calibration: ECE 0.054.

Abstention (ensemble confidence): conf>=0.5: keeps 73% at 80.0% accuracy; conf>=0.7: keeps 46% at 86.6% accuracy; conf>=0.9: keeps 11% at 93.8% accuracy
| class | n | kept@0.5 | recall_kept@0.5 | kept@0.7 | recall_kept@0.7 | kept@0.9 | recall_kept@0.9 |
|---|---|---|---|---|---|---|---|
| Wheat | 230 | 0.826 | 0.921 | 0.617 | 0.965 | 0.200 | 1.000 |
| Fallow | 169 | 0.728 | 0.821 | 0.497 | 0.833 | 0.041 | 0.714 |
| Mustard | 83 | 0.554 | 0.522 | 0.145 | 0.250 | 0.024 | 0.000 |
| Maize | 41 | 0.805 | 0.818 | 0.585 | 0.875 | 0.244 | 1.000 |
| Pulses | 16 | 0.438 | 0.000 | 0.062 | 0.000 | 0.000 | - |
| Sugarcane | 23 | 0.739 | 0.824 | 0.087 | 1.000 | 0.000 | - |
| Other | 22 | 0.591 | 0.154 | 0.182 | 0.000 | 0.000 | - |

## Test set 2: held-out region (830 fields; classes absent there count as errors if predicted)

| model | accuracy | macro-F1 | macro-F1 solid classes |
|---|---|---|---|
| majority class | 0.418 [0.376, 0.469] | 0.118 [0.109, 0.128] | 0.197 [0.182, 0.213] |
| region prior | 0.418 [0.376, 0.469] | 0.118 [0.109, 0.128] | 0.197 [0.182, 0.213] |
| XGBoost (fair ref.) | 0.671 [0.627, 0.709] | 0.348 [0.310, 0.389] | 0.581 [0.516, 0.649] |
| FINAL ensemble | 0.617 [0.575, 0.657] | 0.338 [0.307, 0.363] | 0.550 [0.504, 0.593] |

Paired block-bootstrap differences (95% interval):
|  | macro-F1 | macro-F1 solid classes |
|---|---|---|
| ensemble minus XGBoost (fair ref.) | -0.010 [-0.040, +0.021] | -0.030 [-0.070, +0.012] |
| ensemble minus region prior | +0.219 [+0.190, +0.248] | +0.353 [+0.312, +0.400] |

Per-class F1 (support = fields of that class in this test set):
| class | support | FINAL ensemble | XGBoost (fair ref.) | region prior | note |
|---|---|---|---|---|---|
| Wheat | 347 | 0.753 | 0.743 | 0.590 |  |
| Fallow | 23 | 0.179 | 0.262 | 0.000 | noisy (<30 fields) |
| Mustard | 360 | 0.718 | 0.737 | 0.000 |  |
| Pulses | 56 | 0.000 | 0.000 | 0.000 |  |
| Other | 44 | 0.042 | 0.000 | 0.000 |  |

Optical removed at inference: macro-F1 0.320 (with optical 0.338). Calibration: ECE 0.093.

Abstention (ensemble confidence): conf>=0.5: keeps 48% at 74.1% accuracy; conf>=0.7: keeps 18% at 83.7% accuracy; conf>=0.9: keeps 2% at 95.0% accuracy
| class | n | kept@0.5 | recall_kept@0.5 | kept@0.7 | recall_kept@0.7 | kept@0.9 | recall_kept@0.9 |
|---|---|---|---|---|---|---|---|
| Wheat | 347 | 0.715 | 0.923 | 0.363 | 0.976 | 0.055 | 1.000 |
| Fallow | 23 | 0.435 | 0.400 | 0.043 | 0.000 | 0.000 | - |
| Mustard | 360 | 0.311 | 0.554 | 0.044 | 0.000 | 0.003 | 0.000 |
| Pulses | 56 | 0.214 | 0.000 | 0.018 | 0.000 | 0.000 | - |
| Other | 44 | 0.364 | 0.000 | 0.068 | 0.000 | 0.000 | - |

Figures: figures/phase8_confusion_fast.png. Predictions for all 6044 fields: data/processed/final_predictions_fast.parquet (`in_training` marks fields the model was fitted on: their predictions are not held-out).
