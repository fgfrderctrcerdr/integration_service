# VeriPulse (integrators) — FastAPI photo-matching app.
# Build target: Azure Container Apps. Image is built in ACR via `az acr build`.
FROM python:3.12-slim

# Runtime system deps:
#   libheif1 — HEIC/HEIF decoding for pillow-heif (iPhone photos)
# Pillow/psycopg2/asyncpg/bcrypt/reportlab all ship binary wheels, so no compiler needed.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libheif1 fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    ENV=production \
    PORT=8000

WORKDIR /app

# Install deps first for layer caching.
COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

# App code.
COPY . .

# Run as non-root; /app must be writable for the scratch ./storage dir the app creates.
RUN useradd -m -u 10001 appuser && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

# Container Apps injects PORT; default 8000 for local runs.
CMD ["sh", "-c", "uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips '*'"]
