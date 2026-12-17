# Phase 4 summary: spatial CV on the pool (3244 fields), test sets untouched

Reference model: XGB_fused. d_vs_ref = macro-F1 difference; the 95% interval comes from a paired block bootstrap
(300 resamples of 10 km blocks), so "clearly_different = no" means the gap is within noise.
macroF1_5cls scores only Wheat, Fallow, Mustard, Maize and Sugarcane (the classes with enough fields to score reliably).
Ensembles pick their members by CV score, so their numbers are slightly optimistic.

## All models
| model | accuracy | balanced_acc | macro_F1 | macroF1_5cls | fold_std | d_vs_ref | ci_lo | ci_hi | clearly_different |
|---|---|---|---|---|---|---|---|---|---|
| ENS top3 all | 0.714 | 0.581 | 0.546 | 0.691 | 0.045 | 0.047 | 0.025 | 0.065 | yes |
| ENS top3 deep | 0.714 | 0.581 | 0.546 | 0.691 | 0.045 | 0.047 | 0.025 | 0.065 | yes |
| Fusion_moddrop | 0.710 | 0.575 | 0.541 | 0.689 | 0.044 | 0.042 | 0.024 | 0.061 | yes |
| TempCNN | 0.705 | 0.571 | 0.541 | 0.687 | 0.046 | 0.042 | 0.023 | 0.063 | yes |
| Transformer_SSL | 0.695 | 0.576 | 0.534 | 0.676 | 0.047 | 0.035 | 0.014 | 0.057 | yes |
| Transformer | 0.695 | 0.571 | 0.533 | 0.670 | 0.044 | 0.034 | 0.014 | 0.053 | yes |
| TempCNN_moddrop | 0.711 | 0.564 | 0.533 | 0.691 | 0.045 | 0.034 | 0.018 | 0.048 | yes |
| LSTM_fused_masked | 0.698 | 0.557 | 0.529 | 0.675 | 0.051 | 0.030 | 0.009 | 0.050 | yes |
| LSTM_fused_interp | 0.698 | 0.546 | 0.523 | 0.665 | 0.051 | 0.024 | 0.006 | 0.041 | yes |
| ENS XGB+LSTM | 0.727 | 0.534 | 0.519 | 0.684 | 0.041 | 0.020 | 0.007 | 0.034 | yes |
| XGB_fused | 0.723 | 0.514 | 0.499 | 0.681 | 0.036 | 0.000 | 0.000 | 0.000 | - |
| XGB_optical | 0.703 | 0.501 | 0.490 | 0.658 | 0.028 | -0.009 | -0.025 | 0.007 | no |
| RF_fused | 0.725 | 0.494 | 0.488 | 0.669 | 0.023 | -0.011 | -0.030 | 0.006 | no |
| RF_optical | 0.699 | 0.470 | 0.463 | 0.634 | 0.021 | -0.036 | -0.058 | -0.020 | yes |
| XGB_sar | 0.684 | 0.462 | 0.455 | 0.622 | 0.035 | -0.044 | -0.061 | -0.025 | yes |
| RF_sar | 0.691 | 0.445 | 0.440 | 0.616 | 0.029 | -0.059 | -0.076 | -0.040 | yes |
| region prior | 0.628 | 0.365 | 0.297 | 0.415 | - | - | - | - | - |

## Per-class F1
| class | n_fields | ENS top3 all | XGB_fused | region prior |
|---|---|---|---|---|
| Wheat | 1282 | 0.851 | 0.849 | 0.728 |
| Fallow | 924 | 0.756 | 0.762 | 0.751 |
| Mustard | 460 | 0.551 | 0.552 | 0.000 |
| Maize | 233 | 0.747 | 0.755 | 0.597 |
| Pulses | 90 | 0.124 | 0.048 | 0.000 |
| Sugarcane | 129 | 0.550 | 0.489 | 0.000 |
| Other | 126 | 0.242 | 0.037 | 0.000 |

## Robustness: optical removed at inference (cloud/fog stress test)
| model | macro_F1_with_optical | macro_F1_optical_removed | drop |
|---|---|---|---|
| Fusion_moddrop_optical_removed | 0.541 | 0.480 | 0.061 |
| TempCNN_moddrop_optical_removed | 0.533 | 0.479 | 0.054 |
| TempCNN_optical_removed | 0.541 | 0.199 | 0.342 |
| Transformer_SSL_optical_removed | 0.534 | 0.161 | 0.373 |
| Transformer_optical_removed | 0.533 | 0.214 | 0.319 |

## Calibration of ENS top3 all (temperature fitted on the other folds)
ECE before 0.024 -> after 0.033;  NLL before 0.916 -> after 0.918;  temperatures {0: 1.079616901487292, 1: 1.0008273268866568, 2: 1.0819555881723562, 3: 1.0879217364947824, 4: 1.0536752630034674}

## Abstention: predictions below a confidence are flagged "uncertain"
| min_confidence | coverage | accuracy_on_kept |
|---|---|---|
| 0.0 | 1.000 | 0.714 |
| 0.5 | 0.788 | 0.800 |
| 0.6 | 0.692 | 0.834 |
| 0.7 | 0.573 | 0.858 |
| 0.8 | 0.423 | 0.879 |
| 0.9 | 0.155 | 0.889 |


Figures: figures/phase4_models.png, figures/phase4_confusion.png
