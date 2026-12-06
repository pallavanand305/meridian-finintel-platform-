FROM python:3.11-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app:/app/services/ingestion-worker
WORKDIR /app
COPY pyproject.toml README.md requirements.lock ./
COPY libs ./libs
COPY services/ingestion-worker ./services/ingestion-worker
RUN pip install -r requirements.lock \
    && pip install --no-deps -e . \
    && useradd --create-home --uid 10001 appuser \
    && chown -R appuser /app
USER appuser
EXPOSE 8002
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8002/healthz')"
CMD ["uvicorn", "ingestion.service:app", "--host", "0.0.0.0", "--port", "8002"]
