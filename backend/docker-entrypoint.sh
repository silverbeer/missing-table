#!/bin/bash
# Docker entrypoint script for backend container
#
# Supports two modes:
# 1. API mode (default): Runs FastAPI with uvicorn
# 2. Worker mode: Runs Celery worker
#
# Usage:
#   docker run <image>                    # Runs API mode
#   docker run <image> worker             # Runs Celery worker
#   docker run <image> worker --loglevel=debug  # Celery worker with debug logging
#
# Both run from the image's virtualenv (on PATH), never through `uv run`: that
# re-checks the lock at every start and fetches the git-sourced packages to do
# it, so a pod could not start while GitHub was unreachable (SB-2284).
# UVICORN_WORKERS sets the API's process count (default 1, as in prod).

set -e

MODE="${1:-api}"

# Say which commit this is before doing anything else (SB-860). The worker has
# no /api/version, so this line is the only way to answer "is the fix live?"
# without grepping the container filesystem.
echo "📌 build: ${GIT_SHA:-unknown}"
if [ "${GIT_SHA:-unknown}" = "unknown" ]; then
    echo "⚠️  built without --build-arg GIT_SHA; the running commit is unrecorded"
fi

if [ "$MODE" = "worker" ]; then
    echo "🔄 Starting Celery worker..."
    shift  # Remove 'worker' from arguments
    exec python -m celery -A celery_app worker "$@"
else
    echo "🚀 Starting FastAPI application..."
    exec uvicorn app:app --host 0.0.0.0 --port 8000 --workers "${UVICORN_WORKERS:-1}"
fi
