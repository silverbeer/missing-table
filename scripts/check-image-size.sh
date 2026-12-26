#!/usr/bin/env bash
# Fail when a built image is over its size budget (SB-1220).
#
#   scripts/check-image-size.sh <image> [budget-MB]
#
# Size is the image's filesystem as the container sees it (`du -sx /`), not
# `docker image inspect`'s .Size: that reports compressed content on some
# engines and unpacked bytes on others, so a built and a pulled copy of the
# same image disagree by 15x. The backend went from 1,457 MB to 375 MB when it
# stopped shipping dead dependencies, the dev group and build tools; the
# budget leaves ~20% headroom, so a new heavyweight dependency is a decision.
# Raise it in this file, with the reason, when one is.
set -euo pipefail

IMAGE="${1:?usage: check-image-size.sh <image> [budget-MB]}"
BUDGET_MB="${2:-${BACKEND_IMAGE_BUDGET_MB:-450}}"

size_mb=$(docker run --rm --entrypoint sh "$IMAGE" -c 'du -sxm / 2>/dev/null | tail -1' | cut -f1)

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
