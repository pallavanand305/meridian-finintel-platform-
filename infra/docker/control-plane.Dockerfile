FROM python:3.11-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app:/app/services/control-plane
WORKDIR /app
COPY pyproject.toml README.md ./
COPY libs ./libs
COPY services/control-plane ./services/control-plane
RUN pip install -e . "django>=5.0" "djangorestframework>=3.14" "gunicorn>=21" "uvicorn[standard]>=0.29" \
    && useradd --create-home --uid 10001 appuser \
    && chown -R appuser /app
USER appuser
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz')"
CMD ["gunicorn", "controlplane.wsgi:application", "-b", "0.0.0.0:8000", "-w", "2", "-k", "uvicorn.workers.UvicornWorker"]
