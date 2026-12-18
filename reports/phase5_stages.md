# Phase 5: growth stages

Stages follow FAO-56 (initial, development, mid-season, late-season) so Phase 7 can use them for crop coefficients. They come from each field's own NDVI curve over the whole season (retrospective); no stage labels exist, so the checks below are plausibility checks.

## What the curves look like (all fields)
|  | fields |
|---|---|
| crop cycle | 4252 |
| standing crop (flat, green) | 633 |
| no crop cycle (flat, low) | 1159 |
| too few observations | 0 |

Reliable calendars (peak actually observed): 92.5% of fields.

## Calendar per surveyed crop (reliable crop-cycle fields; sowing = pre-season NDVI minimum, harvest = NDVI back near its post-season level)
| class | n | crop_cycle | standing | flat_low | reliable | sowing | peak | harvest | days_median | days_p25 | days_p75 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Wheat | 1879 | 0.92 | 0.03 | 0.05 | 0.91 | 06 Dec | 24 Feb | 05 Apr | 136.00 | 120.00 | 144.00 |
| Fallow | 1152 | 0.28 | 0.20 | 0.52 | 0.96 | 20 Nov | 24 Feb | 05 Apr | 136.00 | 112.00 | 152.00 |
| Mustard | 915 | 0.86 | 0.05 | 0.09 | 0.87 | 12 Nov | 31 Jan | 28 Mar | 144.00 | 128.00 | 152.00 |
| Maize | 275 | 0.93 | 0.06 | 0.01 | 1.00 | 20 Nov | 24 Feb | 13 Apr | 144.00 | 128.00 | 168.00 |
| Pulses | 162 | 0.83 | 0.06 | 0.11 | 0.92 | 20 Nov | 16 Feb | 05 Apr | 144.00 | 136.00 | 152.00 |
| Sugarcane | 154 | 0.18 | 0.39 | 0.43 | 0.92 | 22 Dec | 24 Feb | 05 Apr | 120.00 | 108.00 | 140.00 |
| Other | 192 | 0.56 | 0.20 | 0.24 | 0.96 | 20 Nov | 16 Feb | 05 Apr | 144.00 | 120.00 | 152.00 |

## Plausibility checks (WARN = look at the figures; not an accuracy score)
- PASS: Wheat: median peak date within 02-05..03-25 (24 Feb)
- PASS: Wheat: median season length within 90-175 days (136 d)
- PASS: Mustard: median peak date within 01-10..02-25 (31 Jan)
- PASS: Mustard: median season length within 80-150 days (144 d)
- PASS: Maize: median peak date within 02-15..04-15 (24 Feb)
- PASS: Maize: median season length within 90-170 days (144 d)
- PASS: Pulses: median peak date within 01-10..03-10 (16 Feb)
- PASS: Pulses: median season length within 80-150 days (144 d)
- WARN: Sugarcane: at least 50% classed as 'standing crop (flat, green)' (39%)
- PASS: Fallow: at least 50% classed as 'no crop cycle (flat, low)' (52%)

## Wheat calendar by region
| region | n | sowing | peak | harvest |
|---|---|---|---|---|
| 0 | 1136 | 06 Dec | 24 Feb | 05 Apr |
| 2 | 345 | 20 Nov | 08 Feb | 05 Apr |
| 3 | 91 | 14 Dec | 24 Feb | 05 Apr |

## Cross-check with radar: timing of the VH peak vs the NDVI peak (independent sensor)
| class | n | spearman_rho | median_lag_windows(VH-NDVI) |
|---|---|---|---|
| Wheat | 1572 | 0.02 | -15.00 |
| Fallow | 284 | 0.07 | -7.50 |
| Mustard | 672 | -0.11 | 1.00 |
| Maize | 255 | 0.15 | -5.00 |
| Pulses | 121 | -0.10 | -7.00 |
| Other | 99 | 0.01 | -4.00 |
A positive correlation means two different sensors agree on when each field peaks. A lag of 1-3 windows is normal (radar responds to canopy structure, optical to greenness).

Figures: figures/phase5_stage_share.png (stage mix per window), figures/phase5_examples.png (random reliable fields with their stages shaded).
Limitations: retrospective (needs the whole season, so a live in-season version would be a different, causal algorithm); sowing is proxied by the pre-season NDVI minimum; in fog-hit windows the optical curve is interpolated, so fields whose peak falls in a gap are flagged unreliable.
