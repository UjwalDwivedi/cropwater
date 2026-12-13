# cropwater: crop type, moisture stress and irrigation advisory (Phase 0)

Phase 0 turns "which region/season/classes?" into reproducible, rule-based decisions
driven by `configs/project.yaml`.

## Run order
```bash
pip install -r requirements.txt && pip install -e .
pytest -q                              # pipeline verified on synthetic data
bash scripts/00_download_labels.sh     # AgriFieldNet labels (~0.33 GB)
python scripts/01_build_fields.py      # label rasters -> field polygons (+5 m buffer)
python scripts/02_audit_labels.py      # class counts, class merge, region clusters
python scripts/03_select_aoi.py        # pick pilot AOI (use --pick N for another candidate)
python scripts/04_command_area.py      # OSM canal zones, or --from-file official boundary
python scripts/00_check_gee.py --project YOUR_GCP_PROJECT
python scripts/05_check_phase0.py      # exit criteria + reports/phase0_decision_log.md
```
