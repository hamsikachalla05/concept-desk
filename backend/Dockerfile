# Concept Desk API with local OCR for PDF uploads (docs/PDF_UPLOADS.md, "Production").
# Built and run on Linux only; not yet tested on Render. Tesseract: English only for the beta.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    # Tesseract's own threads: one per OCR run keeps memory and CPU predictable on a small host.
    OMP_THREAD_LIMIT=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app ./app
COPY scripts ./scripts

# Run as an unprivileged user; it needs no write access except the system temporary folder.
RUN useradd --create-home --uid 10001 concept && chown -R concept /app
USER concept

ENV APP_ENV=production
ENV RATE_LIMIT_ANALYSES_PER_HOUR=0 LIMIT_REPORTS_PER_DESK_PER_DAY=0 LIMIT_REPORTS_TOTAL_PER_DAY=20
EXPOSE 10000
HEALTHCHECK --interval=60s --timeout=5s CMD python -c "import urllib.request,os;urllib.request.urlopen('http://127.0.0.1:'+os.environ.get('PORT','10000')+'/healthz',timeout=4)"
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-10000} --workers 1 --no-proxy-headers"]
