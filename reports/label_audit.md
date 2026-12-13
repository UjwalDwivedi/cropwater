# Label audit

- Fields: 7081 (train/labelled 5551, test/unlabelled 1530)
- Usable after 5 m inner buffer (>= 4 px): 6044
- Fields too small after buffering: 14.6%
- Median field area: 2,300 m²

## Raw crop table (labelled, usable)
| crop_id | fields_all | fields_usable | area_ha_usable | median_field_m2 | name |
|---|---|---|---|---|---|
| 1 | 2031 | 1879 | 476.0 | 2,600.0 | Wheat |
| 4 | 1641 | 1152 | 200.4 | 1,500.0 | Fallow |
| 2 | 990 | 915 | 318.8 | 3,000.0 | Mustard |
| 9 | 293 | 275 | 53.2 | 2,400.0 | Maize |
| 6 | 163 | 154 | 35.0 | 2,800.0 | Sugarcane |
| 36 | 129 | 94 | 21.0 | 1,500.0 | Rice |
| 3 | 103 | 92 | 16.3 | 2,200.0 | Lentil |
| 13 | 59 | 56 | 25.3 | 4,700.0 | Gram |
| 8 | 48 | 45 | 23.4 | 5,200.0 | Garlic |
| 15 | 41 | 32 | 4.8 | 1,800.0 | Potato |
| 5 | 23 | 14 | 2.6 | 1,200.0 | Green pea |
| 16 | 16 | 11 | 1.2 | 1,500.0 | Berseem |
| 14 | 14 | 10 | 4.8 | 1,850.0 | Coriander |

## Final classes (merge rule: groups {'Pulses': [3, 5, 13]}, min 150 fields)
|  | fields |
|---|---|
| Wheat | 1879 |
| Fallow | 1152 |
| Mustard | 915 |
| Maize | 275 |
| Other | 192 |
| Pulses | 162 |
| Sugarcane | 154 |

Demoted to Other: ['Rice', 'Garlic', 'Potato', 'Berseem', 'Coriander']

## Region clusters (name these states by looking at figures/field_map.png)
| region_id | n_fields | lon | lat | top_classes |
|---|---|---|---|---|
| 0 | 2845 | 81.9 | 27.5 | Wheat:1577, Mustard:520, Fallow:407 |
| 1 | 1190 | 83.5 | 19.3 | Fallow:1069, Other:107, Maize:9 |
| 2 | 839 | 76.7 | 24.9 | Mustard:363, Wheat:351, Pulses:58 |
| 3 | 677 | 87.6 | 25.6 | Maize:273, Fallow:142, Mustard:104 |

Figures: figures/class_counts.png, figures/field_map.png, figures/field_area_hist.png
