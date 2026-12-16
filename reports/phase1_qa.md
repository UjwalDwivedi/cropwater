# Phase 1 QA (rabi_2021_22)

Cube: 6044 fields x 25 windows x 17 channels (+7 weather channels)
S2 observed windows per field: median 19 of 25; fields with < 10 observed: 0

## Checks (WARN = look at the figures and run 15_diagnose_cube.py before trusting the data)
- PASS: Wheat NDVI peaks 5 Feb - 25 Mar (region 0, n=1432) (2022-02-24, NDVI 0.73)
- PASS: Mustard peaks before wheat (region 0, n>=458) (mustard 2022-02-16 vs wheat 2022-02-24)
- WARN: Fallow peak NDVI >= 0.2 below wheat (region 0, n>=274) (fallow 0.55 vs wheat 0.73)
- PASS: Sugarcane greener than fallow in Oct-Dec (region 0, n>=154) (0.44 vs 0.35)
- PASS: NDVI < 0 in under 1% of observations (0.25%)
- WARN: |NDVI| >= 0.99 in under 0.1% of observations (division artefacts) (0.102%)
- PASS: Sentinel-2 observed in >= 70% of field-windows (79.5%, worst window 19%)
- PASS: Sentinel-1 observed in >= 90% of field-windows (99.9%)
- PASS: No field entirely unobserved by Sentinel-2 (0 fields)
- PASS: Mean daily ET0 between 1.5 and 5 mm/day (3.17)

Figures: figures/class_curves.png, figures/coverage.png
