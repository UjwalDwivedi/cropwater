# Phase 4 deep models: 5-fold spatial CV on the pool

**FAST MODE: numbers are meaningless**

| model | accuracy | macro_F1 | seed_std | macro_F1_optical_removed | drop_when_optical_removed | minutes |
|---|---|---|---|---|---|---|
| TempCNN | 0.714 | 0.512 | 0.002 | 0.234 | 0.279 | 0.081 |
| Fusion moddrop | 0.705 | 0.510 | 0.002 | 0.424 | 0.086 | 0.082 |
| TempCNN moddrop | 0.710 | 0.502 | 0.003 | 0.423 | 0.079 | 0.049 |
| Transformer SSL | 0.687 | 0.451 | 0.005 | 0.162 | 0.289 | 0.285 |
| Transformer | 0.676 | 0.435 | 0.004 | 0.145 | 0.290 | 0.152 |

Run scripts/22_compare_and_calibrate.py for the full comparison with Phase 3, ensembles and significance tests.
