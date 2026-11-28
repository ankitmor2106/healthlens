# HealthLens AI backend (API + worker share this image)
# Build:  docker build -f backend/Dockerfile -t healthlens-backend .
FROM python:3.12-slim-bookworm AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    HF_HOME=/models/huggingface \
    PADDLEOCR_HOME=/models/paddleocr

# Tesseract (secondary OCR engine), OpenCV/Paddle runtime libraries, curl for health checks.
RUN apt-get update && apt-get install -y --no-install-recommends \
        tesseract-ocr tesseract-ocr-eng libglib2.0-0 libgomp1 libgl1 curl \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /usr/local/bin/uv

WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
# INSTALL_EXTRAS: "ml ocr-paddle" (full) or "ml" (CPU-light, Tesseract-only OCR)
ARG INSTALL_EXTRAS="ml ocr-paddle"
RUN uv sync --frozen --no-dev $(for e in $INSTALL_EXTRAS; do printf -- "--extra %s " "$e"; done)

COPY backend/app ./app
COPY knowledge_base /app/knowledge_base
COPY database /app/database

RUN useradd --create-home --uid 10001 healthlens && mkdir -p /models /app/.data && chown -R healthlens /models /app/.data
USER healthlens

ENV PATH="/app/backend/.venv/bin:$PATH" \
    KNOWLEDGE_BASE_DIR=/app/knowledge_base \
    LOCAL_STORAGE_DIR=/app/.data/storage

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s CMD curl -fsS http://localhost:8000/health || exit 1
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*", "--timeout-keep-alive", "75"]
