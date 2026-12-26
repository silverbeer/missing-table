#!/usr/bin/env bash
# Fail when a built image is over its size budget (SB-1220).
#
#   scripts/check-image-size.sh <image> [budget-MB]
#
# The budget is the uncompressed size `docker image inspect` reports on the CI
# runner. The backend went from ~2.0 GB to ~0.4 GB when it stopped shipping
# dead dependencies, the dev group and the build tools; the budget sits a
# little above that so a new heavyweight dependency has to be a decision.
# Raise it in this file, with the reason, when one is.
#
# Locally (Docker Desktop / Rancher with containerd) the inspected size can
# differ from the runner's; CI is the number that counts.
set -euo pipefail

IMAGE="${1:?usage: check-image-size.sh <image> [budget-MB]}"
BUDGET_MB="${2:-${BACKEND_IMAGE_BUDGET_MB:-600}}"

bytes=$(docker image inspect --format '{{.Size}}' "$IMAGE")
size_mb=$((bytes / 1000000))

echo "image:  $IMAGE"
echo "size:   ${size_mb} MB"
echo "budget: ${BUDGET_MB} MB"

if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
  echo "| \`$IMAGE\` | ${size_mb} MB | budget ${BUDGET_MB} MB |" >>"$GITHUB_STEP_SUMMARY"
fi

if [ "$size_mb" -gt "$BUDGET_MB" ]; then
  echo "::error::$IMAGE is ${size_mb} MB, over its ${BUDGET_MB} MB budget. See docs/05-deployment/image-size.md." >&2
  exit 1
fi
