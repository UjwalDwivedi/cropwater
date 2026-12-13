.PHONY: setup download fields audit aoi command check test all
setup:
	pip install -r requirements.txt && pip install -e .
download:
	bash scripts/00_download_labels.sh
fields:
	python scripts/01_build_fields.py
audit:
	python scripts/02_audit_labels.py
aoi:
	python scripts/03_select_aoi.py
command:
	python scripts/04_command_area.py
check:
	python scripts/05_check_phase0.py
test:
	pytest -q
all: fields audit aoi command check
