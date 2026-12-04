# card-renderer (SB-2007): FastAPI + Playwright headless Chromium.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

WORKDIR /app

COPY requirements.txt .
# --only-shell: the headless shell alone, not the full Chromium build.
# --with-deps pulls its system libraries and fonts.
# libatomic1: Playwright's bundled Node needs it and slim lacks it.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libatomic1 \
    && pip install --no-cache-dir -r requirements.txt \
    && playwright install --with-deps --only-shell chromium \
    && rm -rf /var/lib/apt/lists/*

RUN useradd --uid 1000 --create-home appuser
COPY app.py .
USER appuser

EXPOSE 8090
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8090"]
