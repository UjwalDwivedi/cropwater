# Phase 4 summary: spatial CV on the pool (3244 fields), test sets untouched

Reference model: **XGB_fused_sqrt3** (seed-averaged, same sqrt class weights as the deep models).
Intervals are 95% from a paired block bootstrap (2000 resamples of 10 km blocks); "clearly_different = no" means the gap is within noise.
`d_vs_ref`/`ci` use all classes; `d5`/`ci5` use only Wheat, Fallow, Mustard, Maize and Sugarcane (the classes with enough fields to score reliably): **judge model quality on the 5-class columns**.
Ablation runs are listed but never used as ensemble members. `ENS fixed3` was chosen in advance (no selection by score); CV-selected ensembles are slightly optimistic.

## All models
| model | kind | accuracy | balanced_acc | macro_F1 | macroF1_5cls | fold_std | d_vs_ref | ci_lo | ci_hi | clearly_different | d5 | ci5_lo | ci5_hi | clearly_different_5cls |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| ENS fixed3 | ensemble | 0.718 | 0.582 | 0.551 | 0.697 | 0.044 | 0.060 | 0.038 | 0.080 | yes | 0.021 | 0.005 | 0.036 | yes |
| Fusion_moddrop | model | 0.710 | 0.575 | 0.541 | 0.689 | 0.044 | 0.050 | 0.028 | 0.070 | yes | 0.013 | -0.003 | 0.030 | no |
| TempCNN | model | 0.705 | 0.571 | 0.541 | 0.687 | 0.046 | 0.049 | 0.027 | 0.070 | yes | 0.011 | -0.005 | 0.028 | no |
| ENS top3 deep (CV-selected) | ensemble | 0.710 | 0.576 | 0.541 | 0.688 | 0.042 | 0.049 | 0.026 | 0.071 | yes | 0.011 | -0.005 | 0.029 | no |
| Transformer_SSL | model | 0.700 | 0.579 | 0.537 | 0.679 | 0.047 | 0.046 | 0.024 | 0.066 | yes | 0.002 | -0.017 | 0.023 | no |
| Transformer | model | 0.695 | 0.571 | 0.533 | 0.670 | 0.044 | 0.042 | 0.020 | 0.063 | yes | -0.006 | -0.023 | 0.012 | no |
| TempCNN_moddrop | model | 0.711 | 0.564 | 0.533 | 0.691 | 0.045 | 0.041 | 0.023 | 0.058 | yes | 0.014 | -0.001 | 0.031 | no |
| LSTM_fused_masked | model | 0.698 | 0.557 | 0.529 | 0.675 | 0.051 | 0.037 | 0.016 | 0.058 | yes | -0.001 | -0.018 | 0.015 | no |
| LSTM_fused_interp | model | 0.698 | 0.546 | 0.523 | 0.665 | 0.051 | 0.031 | 0.013 | 0.049 | yes | -0.011 | -0.027 | 0.006 | no |
| ENS ref+LSTM | ensemble | 0.732 | 0.533 | 0.522 | 0.690 | 0.036 | 0.031 | 0.017 | 0.045 | yes | 0.014 | 0.002 | 0.026 | yes |
| XGB_fused | model | 0.723 | 0.514 | 0.499 | 0.681 | 0.036 | 0.008 | -0.002 | 0.018 | no | 0.005 | -0.005 | 0.015 | no |
| XGB_fused_sqrt3 | model | 0.726 | 0.500 | 0.491 | 0.676 | 0.037 | 0.000 | 0.000 | 0.000 | - | 0.000 | 0.000 | 0.000 | - |
| XGB_optical | model | 0.703 | 0.501 | 0.490 | 0.658 | 0.028 | -0.002 | -0.019 | 0.015 | no | -0.018 | -0.033 | -0.000 | yes |
| RF_fused | model | 0.725 | 0.494 | 0.488 | 0.669 | 0.023 | -0.003 | -0.020 | 0.013 | no | -0.007 | -0.023 | 0.010 | no |
| RF_optical | model | 0.699 | 0.470 | 0.463 | 0.634 | 0.021 | -0.029 | -0.047 | -0.011 | yes | -0.042 | -0.063 | -0.020 | yes |
| XGB_sar | model | 0.684 | 0.462 | 0.455 | 0.622 | 0.035 | -0.036 | -0.051 | -0.021 | yes | -0.054 | -0.073 | -0.037 | yes |
| RF_sar | model | 0.691 | 0.445 | 0.440 | 0.616 | 0.029 | -0.051 | -0.068 | -0.034 | yes | -0.060 | -0.081 | -0.040 | yes |
| region prior | baseline | 0.628 | 0.365 | 0.297 | 0.415 | - | - | - | - | - | - | - | - | - |

Ensemble members: ENS fixed3: TempCNN, TempCNN_moddrop, Fusion_moddrop; ENS ref+LSTM: XGB_fused_sqrt3, LSTM_fused_interp; ENS top3 deep (CV-selected): Fusion_moddrop, TempCNN, Transformer_SSL

## Per region (macro-F1 over the classes present in that region; the region prior is the bar)
| model | F1 r0 (n=2064) | F1 r1 (n=663) | F1 r3 (n=517) | acc r0 | acc r1 | acc r3 |
|---|---|---|---|---|---|---|
| region prior | 0.106 | 0.189 | 0.101 | 0.590 | 0.899 | 0.433 |
| ENS fixed3 | 0.436 | 0.233 | 0.438 | 0.697 | 0.867 | 0.609 |
| Fusion_moddrop | 0.412 | 0.227 | 0.429 | 0.687 | 0.864 | 0.605 |
| TempCNN | 0.419 | 0.223 | 0.433 | 0.685 | 0.848 | 0.603 |
| ENS top3 deep (CV-selected) | 0.431 | 0.228 | 0.422 | 0.690 | 0.860 | 0.598 |
| Transformer_SSL | 0.435 | 0.217 | 0.418 | 0.685 | 0.836 | 0.590 |
| Transformer | 0.402 | 0.226 | 0.429 | 0.680 | 0.819 | 0.594 |
| TempCNN_moddrop | 0.436 | 0.212 | 0.430 | 0.693 | 0.849 | 0.605 |
| LSTM_fused_masked | 0.413 | 0.233 | 0.441 | 0.670 | 0.852 | 0.613 |
| LSTM_fused_interp | 0.395 | 0.203 | 0.463 | 0.677 | 0.830 | 0.611 |
| ENS ref+LSTM | 0.440 | 0.194 | 0.449 | 0.707 | 0.891 | 0.625 |
| XGB_fused | 0.398 | 0.187 | 0.420 | 0.699 | 0.881 | 0.615 |
| XGB_fused_sqrt3 | 0.408 | 0.189 | 0.429 | 0.698 | 0.891 | 0.627 |
| XGB_optical | 0.434 | 0.193 | 0.412 | 0.672 | 0.879 | 0.598 |
| RF_fused | 0.386 | 0.189 | 0.443 | 0.694 | 0.893 | 0.636 |
| RF_optical | 0.357 | 0.189 | 0.410 | 0.661 | 0.891 | 0.602 |
| XGB_sar | 0.339 | 0.186 | 0.394 | 0.657 | 0.863 | 0.563 |
| RF_sar | 0.325 | 0.189 | 0.375 | 0.656 | 0.893 | 0.574 |

## Per-class F1
| class | n_fields | ENS fixed3 | XGB_fused_sqrt3 | region prior |
|---|---|---|---|---|
| Wheat | 1282 | 0.852 | 0.843 | 0.728 |
| Fallow | 924 | 0.758 | 0.766 | 0.751 |
| Mustard | 460 | 0.564 | 0.551 | 0.000 |
| Maize | 233 | 0.763 | 0.771 | 0.597 |
| Pulses | 90 | 0.124 | 0.018 | 0.000 |
| Sugarcane | 129 | 0.547 | 0.450 | 0.000 |
| Other | 126 | 0.248 | 0.041 | 0.000 |

## Robustness: optical removed at inference (cloud/fog stress test)
| model | macro_F1_with_optical | macro_F1_optical_removed | drop |
|---|---|---|---|
| Fusion_moddrop_optical_removed | 0.541 | 0.480 | 0.061 |
| TempCNN_moddrop_optical_removed | 0.533 | 0.479 | 0.054 |
| TempCNN_optical_removed | 0.541 | 0.199 | 0.342 |
| Transformer_SSL_optical_removed | 0.537 | 0.159 | 0.378 |
| Transformer_optical_removed | 0.533 | 0.214 | 0.319 |

## Calibration of ENS fixed3
ECE raw 0.024 vs temperature-scaled 0.036 (NLL 0.908 vs 0.912); abstention below uses the raw probabilities.

## Abstention (predictions under a confidence threshold are flagged "uncertain")
Overall: conf>=0.5: keeps 80% at 79.8% accuracy; conf>=0.7: keeps 59% at 85.8% accuracy; conf>=0.8: keeps 45% at 87.7% accuracy; conf>=0.9: keeps 21% at 90.1% accuracy.
These overall figures are dominated by Wheat and Fallow and are NOT comparable to the problem statement's 85% accuracy target (a different quantity). Per class:
| class | n | kept@0.5 | recall_kept@0.5 | kept@0.7 | recall_kept@0.7 | kept@0.9 | recall_kept@0.9 | share_of_flagged@0.7 |
|---|---|---|---|---|---|---|---|---|
| Wheat | 1282 | 0.861 | 0.918 | 0.691 | 0.959 | 0.230 | 0.976 | 0.298 |
| Fallow | 924 | 0.818 | 0.775 | 0.610 | 0.844 | 0.238 | 0.886 | 0.271 |
| Mustard | 460 | 0.643 | 0.601 | 0.328 | 0.616 | 0.067 | 0.581 | 0.233 |
| Maize | 233 | 0.880 | 0.917 | 0.738 | 0.942 | 0.416 | 0.979 | 0.046 |
| Pulses | 90 | 0.478 | 0.047 | 0.256 | 0.043 | 0.044 | 0.000 | 0.050 |
| Sugarcane | 129 | 0.767 | 0.828 | 0.512 | 0.864 | 0.054 | 1.000 | 0.047 |
| Other | 126 | 0.722 | 0.231 | 0.437 | 0.109 | 0.127 | 0.062 | 0.054 |


Figures: figures/phase4_models.png, figures/phase4_confusion.png
