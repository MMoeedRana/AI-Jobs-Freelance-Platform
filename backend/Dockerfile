# syntax=docker/dockerfile:1.7
FROM python:3.13-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
# OCR engine for scanned CVs (OpenCV ships as a headless wheel and needs no system libraries).
RUN apt-get update \
 && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng \
 && rm -rf /var/lib/apt/lists/*
RUN pip install --upgrade pip uv
COPY pyproject.toml ./
RUN uv pip install --system -r pyproject.toml
COPY . .
RUN useradd --create-home --uid 10001 nuvra && mkdir -p /app/var/storage && chown -R nuvra /app
USER nuvra
EXPOSE 8000
# Migrations run as a separate step (`alembic upgrade head`) — never implicitly on boot.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
