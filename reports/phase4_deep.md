# Phase 4 deep models: 5-fold spatial CV on the pool

| model | accuracy | macro_F1 | seed_std | macro_F1_optical_removed | drop_when_optical_removed | minutes |
|---|---|---|---|---|---|---|
| Fusion moddrop | 0.710 | 0.541 | 0.003 | 0.480 | 0.061 | 2.255 |
| TempCNN | 0.705 | 0.541 | 0.002 | 0.199 | 0.342 | 1.299 |
| Transformer SSL | 0.695 | 0.534 | 0.005 | 0.161 | 0.373 | 7.236 |
| Transformer | 0.695 | 0.533 | 0.003 | 0.214 | 0.319 | 4.331 |
| TempCNN moddrop | 0.711 | 0.533 | 0.006 | 0.479 | 0.054 | 1.317 |

Run scripts/22_compare_and_calibrate.py for the full comparison with Phase 3, ensembles and significance tests.
