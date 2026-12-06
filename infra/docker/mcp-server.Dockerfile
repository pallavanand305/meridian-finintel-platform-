FROM python:3.15-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app:/app/services/mcp-server
WORKDIR /app
COPY pyproject.toml README.md requirements.lock ./
COPY libs ./libs
COPY services/mcp-server ./services/mcp-server
RUN pip install -r requirements.lock \
    && pip install --no-deps -e . \
    && useradd --create-home --uid 10001 appuser \
    && chown -R appuser /app
USER appuser
EXPOSE 8005
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8005/healthz')"
CMD ["uvicorn", "mcpserver.main:app", "--host", "0.0.0.0", "--port", "8005"]
