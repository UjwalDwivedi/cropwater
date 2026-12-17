# Phase 2 splits (v1, FROZEN)

Test region held out entirely: region 2 (830 labelled fields)
Blocks: 10 km. Buffer: 1.0 km. Folds: 5. Seed 42.

## Fields per role
role
pool                  3244
unlabelled_ssl         976
test_region            830
test_spatial           584
unlabelled_heldout     339
buffer_dropped          71

## Labelled fields per class and role
| cls | pool | test_spatial | test_region | buffer_dropped |
|---|---|---|---|---|
| Fallow | 924 | 169 | 23 | 36 |
| Maize | 233 | 41 | 0 | 1 |
| Mustard | 460 | 83 | 360 | 12 |
| Other | 126 | 22 | 44 | 0 |
| Pulses | 90 | 16 | 56 | 0 |
| Sugarcane | 129 | 23 | 0 | 2 |
| Wheat | 1282 | 230 | 347 | 20 |

## Pool fields per class and CV fold
| cls | 0 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|
| Fallow | 187 | 184 | 190 | 185 | 178 |
| Maize | 47 | 47 | 47 | 46 | 46 |
| Mustard | 94 | 102 | 91 | 82 | 91 |
| Other | 25 | 25 | 26 | 25 | 25 |
| Pulses | 17 | 19 | 18 | 18 | 18 |
| Sugarcane | 16 | 25 | 26 | 26 | 36 |
| Wheat | 265 | 265 | 251 | 257 | 244 |

## Labelled fields per region and role
| region_id | buffer_dropped | pool | test_region | test_spatial |
|---|---|---|---|---|
| 0 | 25 | 2064 | 0 | 371 |
| 1 | 25 | 663 | 0 | 123 |
| 2 | 0 | 0 | 830 | 0 |
| 3 | 21 | 517 | 0 | 90 |

## Baselines to beat (from pool labels only)
|  | accuracy | macro_F1 |
|---|---|---|
| global majority on test_spatial | 0.394 | 0.081 |
| region prior on test_spatial | 0.582 | 0.268 |
| global majority on test_region | 0.418 | 0.118 |

Any model that does not beat the region-prior row is not learning crops.
Classes with fewer than 30 test fields have noisy scores: check the table before quoting them.
