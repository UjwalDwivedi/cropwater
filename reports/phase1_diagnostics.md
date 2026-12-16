# Phase 1 diagnostics

## 1. Regions and Sentinel-2 coverage
        fields    lon    lat  S2_observed  worst_window
region                                                 
0         3073  81.89  27.53        0.710          0.00
1         1035  83.50  19.31        0.883          0.35
2         1013  76.73  24.93        0.903          0.02
3          923  87.62  25.59        0.861          0.01

## 2. NDVI value distribution
quantiles 0.1/1/50/99/99.9%: [-0.087, 0.026, 0.407, 0.881, 0.942]
share < 0: 0.25%   share >= 0.95: 0.09%   share |NDVI|>=0.99: 0.102%

## 3. Haze signature (blue reflectance B2; haze raises it)
low-coverage windows (7): median B2 0.0737   high-coverage windows (18): median B2 0.0700

## 4. Spikes (|NDVI - median of neighbours| > 0.25)
share of observations flagged: 2.78%   in low-coverage windows: 1.18%   in high-coverage windows: 3.06%

## 5. Missingness shortcut test (mask pattern only, no satellite values)
predicts CROP: accuracy 0.575 vs always-majority 0.397
predicts REGION: accuracy 0.964 vs always-majority 0.520

Figures: figures/coverage_by_region.png, figures/curves_by_region.png
