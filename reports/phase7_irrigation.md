# Phase 7: water deficit and irrigation advisory

**What this is.** For each surveyed field and 8-day window: crop water demand ETc = Kc x ET0 (FAO-56, Kc from the Phase 5 growth stages), effective rainfall, a root-zone water balance, and an advisory class: *no irrigation needed* / *irrigate soon* (projected depletion >= 60% of readily available water) / *irrigate urgently* (>= 100%, irrigation due this window).

**What it is not.** There are no irrigation records, so the schedule is SIMULATED: soil at field capacity at sowing, then irrigate whenever depletion would pass the allowable limit. It says when a well-managed field would need water, not when farmers irrigated, and the status of an individual field drifts with its unknown real irrigation dates; the zone totals are more dependable than any single field. Crop = survey label (development choice); soil water capacity is a regional default, not a soil map; everything is validated for plausibility only (sections below), never against measured irrigation.

## Parameters used (FAO-56; verify against Tables 12 and 22 before quoting)
|  | Kc ini/mid/end | root depth m | depletion p |
|---|---|---|---|
| Wheat | 0.30/1.15/0.30 | 0.3-1.0 | 0.55 |
| Mustard | 0.35/1.10/0.35 | 0.3-1.0 | 0.60 |
| Maize | 0.30/1.20/0.60 | 0.3-1.0 | 0.55 |
| Pulses | 0.40/1.05/0.30 | 0.3-0.8 | 0.50 |
| Sugarcane | NDVI-based (1.64 x (NDVI-0.14)) | 1.2-1.2 | 0.65 |
Soil water capacity 140 mm/m, effective rain = 80% above 5 mm per window, irrigation efficiency 60%, max single application 75 mm net.

## Seasonal totals per crop (fields with an observed NDVI peak)
| crop | fields | crop_days | ETc mm | eff. rain mm | net requirement mm | simulated irrigations | net irrigation mm | gross irrigation mm |
|---|---|---|---|---|---|---|---|---|
| Wheat | 1572 | 133 | 314 (279-349) | 50 | 283 | 2.9 | 218 | 363 |
| Mustard | 672 | 139 | 315 (261-360) | 42 | 286 | 2.9 | 217 | 362 |
| Maize | 255 | 146 | 377 (287-474) | 75 | 325 | 3.6 | 267 | 445 |
| Pulses | 121 | 137 | 287 (258-327) | 43 | 259 | 3.3 | 223 | 371 |
| Sugarcane | 141 | 200 | 284 (234-340) | 128 | 237 | 1.6 | 119 | 199 |
Seasonal totals cover only each field's own crop windows. Plausibility ranges are approximate literature values for northern India:
- PASS: Wheat: mean seasonal ETc 314 mm within 300-480 mm
- PASS: Mustard: mean seasonal ETc 315 mm within 220-420 mm
- PASS: Maize: mean seasonal ETc 377 mm within 350-650 mm
- PASS: Pulses: mean seasonal ETc 287 mm within 200-380 mm

## Advisory classes (share of field-windows while the crop is in the field)
| crop | field_windows | no irrigation needed | irrigate soon | irrigate urgently |
|---|---|---|---|---|
| Wheat | 28940 | 0.547 | 0.280 | 0.173 |
| Mustard | 13629 | 0.442 | 0.396 | 0.162 |
| Maize | 4678 | 0.410 | 0.392 | 0.198 |
| Pulses | 2300 | 0.499 | 0.311 | 0.190 |
| Sugarcane | 3850 | 0.655 | 0.282 | 0.064 |

## Check 1: does the no-irrigation depletion track independent soil moisture? (per-field Spearman over time, ERA5-Land surface layer)
|  | fields | median rho | share negative |
|---|---|---|---|
| Wheat | 1725 | -0.68 | 1.00 |
| Mustard | 778 | -0.51 | 0.96 |
| Maize | 253 | -0.50 | 0.98 |
| Pulses | 131 | -0.67 | 0.99 |
| Sugarcane | 154 | -0.81 | 1.00 |
Expected negative (drier soil = more depletion). Both curves share the winter-to-spring drying trend, so this confirms the direction of the physics, not the accuracy of the numbers.

## Check 2: ETc against MODIS actual ET (independent satellite product, 500 m)
|  | fields | windows | rho_shape | ETc/MODIS ET |
|---|---|---|---|---|
| ('Wheat', 0) | 1136 | 24 | 0.38 | 2.10 |
| ('Wheat', 2) | 345 | 21 | 0.34 | 1.70 |
| ('Wheat', 3) | 91 | 22 | 0.01 | 1.16 |
| ('Mustard', 0) | 238 | 23 | 0.37 | 1.99 |
| ('Mustard', 2) | 355 | 22 | 0.35 | 1.62 |
| ('Mustard', 3) | 78 | 25 | -0.73 | 1.49 |
| ('Maize', 3) | 240 | 25 | -0.20 | 1.44 |
| ('Pulses', 0) | 68 | 20 | 0.47 | 2.31 |
| ('Pulses', 2) | 51 | 19 | 0.38 | 1.47 |
| ('Sugarcane', 0) | 141 | 25 | -0.02 | 1.71 |
MODIS pixels (500 m) mix many small fields and bare soil, and MODIS gives actual ET (stressed or not), so expect the SHAPE (rho) to agree better than the magnitude.

## Sensitivity: % change in the season mean per crop when one assumption moves
**Seasonal ETc**
|  | Wheat | Mustard | Maize | Pulses | Sugarcane |
|---|---|---|---|---|---|
| Kc -10% | -10.0 | -10.0 | -10.0 | -10.0 | -10.0 |
| Kc +10% | +10.0 | +10.0 | +10.0 | +10.0 | +10.0 |
| ET0 -10% | -10.0 | -10.0 | -10.0 | -10.0 | -10.0 |
| ET0 +10% | +10.0 | +10.0 | +10.0 | +10.0 | +10.0 |
| soil capacity -25% | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 |
| soil capacity +25% | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 |
| effective rain 50% | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 |
| effective rain 100% | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 |
| harvest 1 window earlier | -9.2 | -8.2 | -8.2 | -8.9 | +0.0 |
| every stage-based crop treated as wheat | +0.0 | +1.3 | -8.3 | +4.3 | -100.0 |
**Seasonal net irrigation**
|  | Wheat | Mustard | Maize | Pulses | Sugarcane |
|---|---|---|---|---|---|
| Kc -10% | -15.3 | -14.2 | -14.6 | -15.4 | -24.5 |
| Kc +10% | +15.4 | +17.1 | +15.0 | +9.6 | +24.5 |
| ET0 -10% | -15.3 | -14.2 | -14.6 | -15.4 | -24.5 |
| ET0 +10% | +15.4 | +17.1 | +15.0 | +9.6 | +24.5 |
| soil capacity -25% | +10.9 | +14.6 | +7.1 | -0.0 | +26.1 |
| soil capacity +25% | -12.0 | -12.0 | -8.4 | -13.1 | -27.3 |
| effective rain 50% | +6.2 | +7.9 | +8.7 | +4.7 | +18.4 |
| effective rain 100% | -4.5 | -4.2 | -4.3 | -4.2 | -11.8 |
| harvest 1 window earlier | -13.2 | -11.5 | -9.3 | -15.3 | +0.0 |
| every stage-based crop treated as wheat | +0.0 | +6.7 | -14.4 | -6.8 | -100.0 |
ETc changes in proportion to Kc and ET0 (about 10% for a 10% shift). Irrigation depth reacts more strongly because it is the small remainder after rain and soil storage. 'Treated as wheat' shows how much the crop map matters; sugarcane is NDVI-based and excluded from that row.

## Canal zones (surveyed fields only)
| zone | fields | mean gross mm per season | peak window (mm gross per field) | surveyed volume m3 (season) |
|---|---|---|---|---|
| far (3-5 km) | 89 | 318.8 | 76.7 | 77886.6 |
| mid (1-3 km) | 62 | 306.5 | 69.9 | 54487.5 |
| near (0-1 km) | 14 | 312.5 | 83.3 | 12062.5 |
| outside (>5 km) | 66 | 311.9 | 86.5 | 65279.4 |
Only labelled fields inside the pilot area are counted, so the volumes are for the SURVEYED sample, not the whole command area; scaling to the full area needs the Phase 4 crop map applied to every field. Zones are OSM canal-distance bands, not an official command-area layer.

Figures: figures/phase7_examples.png, figures/phase7_status_by_window.png, figures/phase7_sensitivity.png, figures/phase7_zone_demand.png, figures/phase7_status_map.png
Not done: no ML refinement of Kc (would need measured ET or irrigation records); no soil map; no sub-field variation (field-mean inputs).
