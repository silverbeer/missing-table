# card-renderer (SB-2007): FastAPI + Playwright headless Chromium.
# Python and dependencies follow docs/02-development/python-toolchain.md:
# the FROM minor matches .python-version, uv is pinned, the lock is enforced.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    UV_PYTHON_DOWNLOADS=never \
    UV_NO_CACHE=1 \
    PATH=/app/.venv/bin:$PATH

COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /uvx /bin/

WORKDIR /app

COPY pyproject.toml uv.lock .python-version ./
# --only-shell: the headless shell alone, not the full Chromium build.
# --with-deps pulls its system libraries and fonts.
# libatomic1: Playwright's bundled Node needs it and slim lacks it.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libatomic1 \
    && uv sync --locked --no-dev \
    && playwright install --with-deps --only-shell chromium \
    && rm -rf /var/lib/apt/lists/*

RUN useradd --uid 1000 --create-home appuser
COPY app.py .
USER appuser

EXPOSE 8090
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8090"]
