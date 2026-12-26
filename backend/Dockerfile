# Production Dockerfile for Sports League Backend
# Python and dependencies follow docs/02-development/python-toolchain.md: the
# FROM minor matches .python-version, uv is pinned, and the lock is enforced.
# Two stages (SB-1220). The builder has git and uv, which only installing the
# dependencies needs; the runtime image gets the finished virtualenv and
# nothing else. Both stages use the same base, so the venv's interpreter
# symlink (/usr/local/bin/python3) resolves the same in each.
FROM python:3.14-slim AS builder

ENV UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy

# `git` is required because uv syncs telegram-notify and discord-notify
# from git+https sources defined in pyproject.toml's [tool.uv.sources].
# No compiler: every locked package ships a wheel for this Python
# (psycopg2-binary bundles libpq).
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# uv, pinned: the same version as [tool.uv] required-version in pyproject.toml.
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /bin/

WORKDIR /app
COPY pyproject.toml uv.lock ./
# --locked: fail the build if uv.lock does not match pyproject.toml, rather
# than install something nobody reviewed.
# --no-dev: the dev group (pytest, ruff, playwright, ...) never ships.
# --no-install-project: the app is copied as source, not installed.
RUN uv sync --locked --no-dev --no-install-project --no-cache


FROM python:3.14-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

# Non-root user, owning /app up front.
#
# SB-860: this used to end with `RUN chown -R appuser:appuser /app` after the
# venv existed. A recursive chown rewrites every file, so Docker stored a
# second full copy of the virtualenv in that layer. Owning the files as they
# are written costs nothing instead.
RUN useradd --create-home --shell /bin/bash appuser && \
    chown appuser:appuser /app

USER appuser

# The finished virtualenv. Nothing in the running pod calls uv: the entrypoint
# starts uvicorn/celery from the venv directly (SB-2284).
COPY --from=builder --chown=appuser:appuser /app/.venv /app/.venv

# Copy application code
COPY --chown=appuser:appuser . .

# Record which commit this image was built from (SB-860).
#
# Declared after the dependency layers so supplying it does not invalidate
# them. Without this, confirming a merged fix was actually running meant
# grepping for function names inside the container filesystem — the worker
# is built locally and has no /api/version to ask.
ARG GIT_SHA=unknown
ENV GIT_SHA=${GIT_SHA}

# Permissions and runtime directories. Cheap layer: touches two paths, not
# the whole tree.
RUN chmod +x /app/docker-entrypoint.sh && \
    mkdir -p /app/logs

# Health check for plain `docker run` (Kubernetes uses its own httpGet probes).
# Python rather than curl, which the runtime image does not carry.
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/health', timeout=5)"]

# Expose port
EXPOSE 8000

# Use entrypoint script to support both API and worker modes
ENTRYPOINT ["/app/docker-entrypoint.sh"]

# Default to API mode
CMD []