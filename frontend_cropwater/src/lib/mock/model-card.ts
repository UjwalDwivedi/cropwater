export const MODEL_CARD = `# CropWater model card

Version: cw-crop-0.4.2
Status: research prototype. Not for insurance or compliance decisions.

## Intended use
Planning support for canal managers and agriculture officers in canal command areas:
crop maps, growth-stage tracking, an experimental moisture-stress flag and irrigation
advisories for surveyed fields. Outputs are guidance for planning, not records of what
happened on the ground.

## Inputs
- Sentinel-2 surface reflectance (optical), 8-day composites
- Sentinel-1 VV/VH backscatter (radar), used to fill optical gaps
- CHIRPS rainfall
- ERA5-Land reference evapotranspiration and soil moisture
- OpenStreetMap canal lines for distance bands

## Components
1. Data cube of 25 eight-day windows per rabi season.
2. Crop classifier with 7 classes: Wheat, Fallow, Mustard, Maize, Pulses, Sugarcane, Other.
3. Growth stages from the smoothed NDVI curve: sowing, peak and harvest windows.
4. Moisture stress: a relative under-performance index from 0 to 1 (experimental).
5. FAO-56 single crop coefficient water balance with a simulated irrigation schedule.

## Validation (Rabi 2021-22)
| Test | Accuracy | Macro-F1 |
| --- | --- | --- |
| Spatial cross-validation | 0.72 | 0.55 |
| Held-out blocks | 0.675 | 0.51 |
| Held-out region (Rajasthan) | 0.711 | 0.41 |

- Pulses and Other are not reliably mapped.
- Confidence is overconfident in regions the model was not trained on.
- Moisture stress: experimental relative under-performance index; independent weather
  validation was weak.
- Advisory: FAO-56 water balance with a simulated schedule; validated for plausibility
  against ERA5 soil moisture and MODIS ET (shape agrees in 2 of 3 regions); not validated
  against irrigation records.

## Limitations
- Rabi 2026-27 is live and has no ground truth. Its accuracy is unverified.
- Volumes cover surveyed fields only, not the whole command area.
- Canal zones are OpenStreetMap canal-distance bands, not an official command-area layer.
- The irrigation schedule is simulated. It does not know when farmers actually irrigated.

## Attribution
Contains modified Copernicus Sentinel data. CHIRPS: Climate Hazards Center, UC Santa Barbara.
ERA5-Land: Copernicus Climate Change Service. Canal lines: OpenStreetMap contributors.
`;
