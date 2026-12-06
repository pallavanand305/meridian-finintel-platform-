FROM python:3.15-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app:/app/services/api-gateway
WORKDIR /app
COPY pyproject.toml README.md requirements.lock ./
COPY libs ./libs
COPY services/api-gateway ./services/api-gateway
RUN pip install -r requirements.lock \
    && pip install --no-deps -e . \
    && useradd --create-home --uid 10001 appuser \
    && chown -R appuser /app
USER appuser
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/healthz')"
CMD ["uvicorn", "gateway.main:app", "--host", "0.0.0.0", "--port", "8080"]
