# Phase 0 decision log

Status: ALL EXIT CRITERIA MET

| Decision | Value |
|---|---|
| Season | rabi_2021_22: 2021-10-15 -> 2022-05-02, 25 x 8-day windows |
| Classes (usable labelled fields) | {'Wheat': 1879, 'Fallow': 1152, 'Mustard': 915, 'Maize': 275, 'Other': 192, 'Pulses': 162, 'Sugarcane': 154} |
| Inner buffer | 5 m |
| Pilot AOI bounds (lon_min, lat_min, lon_max, lat_max) | [82.1696, 27.1392, 82.4772, 27.4132] |
| Labelled usable fields in AOI | 310 |
| Command-area layer | osm_proxy |

## Checks
- PASS: season is a whole number of 8-day windows (25 windows 2021-10-15 -> 2022-05-03)
- PASS: artifact exists: fields.parquet 
- PASS: artifact exists: fields_buffered.parquet 
- PASS: artifact exists: fields_audited.parquet 
- PASS: artifact exists: class_map.json 
- PASS: artifact exists: aoi.geojson 
- PASS: artifact exists: command_area.geojson 
- PASS: >=4 real classes, each >= min fields ({'Wheat': 1879, 'Fallow': 1152, 'Mustard': 915, 'Maize': 275, 'Other': 192, 'Pulses': 162, 'Sugarcane': 154})
- PASS: AOI has >= 300 labelled usable fields (310)
- PASS: command-area layer present (osm_proxy)