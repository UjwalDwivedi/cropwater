# Phase 6: moisture stress

**What the index is.** For each field and window in the development, mid and late stages: how far the field's NDVI/NDWI (or radar VH where optical is missing) falls short of the healthy level (peers' 75th percentile) relative to the peers' 10th percentile. Peers = same crop, same region, same time relative to the field's own NDVI peak (so sowing dates cancel). 0 = healthy like the best peers, 1 = as bad as the worst 10%. Classes: none <0.25, mild, moderate, severe >=0.75.

**What it is not.** No stress labels exist. It is a relative under-performance index: it cannot separate water stress from nutrients, pests, late sowing or poor soil, and a drought hitting all peers equally is invisible to it. The share of fields flagged is partly set by construction, so only the validation tables below say anything about water.

## Stress classes by crop (share of field-windows)
| crop | fields | field_windows | none | mild | moderate | severe | sar_sourced | pooled_envelope_fields |
|---|---|---|---|---|---|---|---|---|
| Wheat | 1628 | 21142 | 0.448 | 0.199 | 0.163 | 0.190 | 0.305 | 0.000 |
| Mustard | 720 | 10447 | 0.448 | 0.206 | 0.157 | 0.188 | 0.224 | 0.001 |
| Maize | 272 | 3887 | 0.458 | 0.197 | 0.167 | 0.178 | 0.115 | 0.070 |
| Pulses | 131 | 1686 | 0.521 | 0.174 | 0.152 | 0.152 | 0.348 | 0.405 |
| Sugarcane | 75 | 1668 | 0.413 | 0.211 | 0.168 | 0.207 | 0.343 | 0.000 |

## Validation 1: does stress relate to independent weather? (Spearman of within crop-region-window anomalies, block-bootstrap 95% interval)
|  | rho | ci_lo | ci_hi | n | expected_sign | interval_excludes_0 |
|---|---|---|---|---|---|---|
| ('Wheat', 'soil moisture (ERA5)') | -0.054 | -0.099 | -0.012 | 21142 | - | yes |
| ('Wheat', 'rain 8d (CHIRPS)') | 0.024 | 0.005 | 0.045 | 21142 | - | yes |
| ('Wheat', 'water demand minus rain, 8d') | -0.057 | -0.078 | -0.035 | 21142 | + | yes |
| ('Wheat', 'same, 3 windows') | -0.058 | -0.094 | -0.027 | 21038 | + | yes |
| ('Mustard', 'soil moisture (ERA5)') | -0.036 | -0.091 | 0.014 | 10447 | - | no |
| ('Mustard', 'rain 8d (CHIRPS)') | -0.008 | -0.027 | 0.014 | 10447 | - | no |
| ('Mustard', 'water demand minus rain, 8d') | -0.033 | -0.061 | -0.002 | 10447 | + | yes |
| ('Mustard', 'same, 3 windows') | -0.071 | -0.102 | -0.032 | 10350 | + | yes |
| ('Maize', 'soil moisture (ERA5)') | -0.060 | -0.162 | 0.036 | 3887 | - | no |
| ('Maize', 'rain 8d (CHIRPS)') | 0.034 | -0.006 | 0.072 | 3887 | - | no |
| ('Maize', 'water demand minus rain, 8d') | -0.018 | -0.055 | 0.025 | 3887 | + | no |
| ('Maize', 'same, 3 windows') | 0.012 | -0.022 | 0.046 | 3852 | + | no |
| ('Pulses', 'soil moisture (ERA5)') | -0.071 | -0.151 | 0.046 | 1686 | - | no |
| ('Pulses', 'rain 8d (CHIRPS)') | 0.024 | -0.019 | 0.075 | 1686 | - | no |
| ('Pulses', 'water demand minus rain, 8d') | -0.039 | -0.087 | 0.013 | 1686 | + | no |
| ('Pulses', 'same, 3 windows') | -0.070 | -0.136 | -0.003 | 1686 | + | yes |
| ('Sugarcane', 'soil moisture (ERA5)') | -0.157 | -0.231 | -0.078 | 1668 | - | yes |
| ('Sugarcane', 'rain 8d (CHIRPS)') | -0.023 | -0.064 | 0.023 | 1668 | - | no |
| ('Sugarcane', 'water demand minus rain, 8d') | 0.013 | -0.043 | 0.074 | 1668 | + | no |
| ('Sugarcane', 'same, 3 windows') | -0.055 | -0.118 | 0.028 | 1548 | + | no |
Expected: negative with soil moisture and rain, positive with water demand minus rain. Weather varies little between neighbouring fields and rabi crops are mostly irrigated, so weak correlations are expected; an interval that excludes zero with the expected sign is supporting evidence, not proof.

## Validation 2: do optical and radar flag the same fields?
| crop | rho_optical_vs_radar | ci_lo | ci_hi | n |
|---|---|---|---|---|
| Wheat | 0.068 | 0.026 | 0.102 | 14609 |
| Mustard | 0.369 | 0.333 | 0.406 | 8069 |
| Maize | 0.291 | 0.254 | 0.332 | 3441 |
| Pulses | 0.335 | 0.256 | 0.427 | 1069 |
| Sugarcane | 0.293 | 0.204 | 0.376 | 1096 |
Two independent sensors agreeing on which fields under-perform is the strongest evidence here that the index measures something real.

Source of each stress value: optical (NDVI+NDWI) where observed, otherwise radar VH. Peer groups with fewer than 60 fields in a region fall back to the crop-wide envelope (`pooled_envelope_fields`).

Figures: figures/phase6_stress_by_window.png, figures/phase6_examples.png
