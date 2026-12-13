#!/usr/bin/env bash
# Download the AgriFieldNet labels (whole dataset is only ~0.33 GB).
# Source Cooperative serves public data over an S3-compatible endpoint, no AWS account needed.
# I could not test this host from my sandbox, so FIRST run the `ls` line and check the layout.
set -euo pipefail
DEST="${1:-data/raw/agrifieldnet}"
mkdir -p "$DEST"

# 1) Look at the bucket layout (expect source/, train_labels/, test_labels/):
aws s3 ls s3://radiantearth/agrifieldnet-competition/ \
  --endpoint-url https://data.source.coop --no-sign-request || {
  echo "ls failed. Fallbacks: (a) download from https://source.coop/radiantearth/agrifieldnet-competition"
  echo "(b) pip install torchgeo; use torchgeo.datasets.AgriFieldNet docs for the download command."
  exit 1
}

# 2) Sync everything (small). Remove the source/ chips if you want only labels:
aws s3 sync s3://radiantearth/agrifieldnet-competition/ "$DEST" \
  --endpoint-url https://data.source.coop --no-sign-request \
  --exclude "source/*"

echo "Done. Expect $DEST/train_labels and $DEST/test_labels"
find "$DEST" -name '*field_ids*.tif' | wc -l
