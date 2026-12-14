FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src
COPY reports/ml/machine_failure_pipeline.joblib /app/reports/ml/machine_failure_pipeline.joblib

RUN python -m pip install --no-cache-dir '.[api,ml,azure]' \
    && groupadd --system app \
    && useradd --system --gid app --create-home app \
    && chmod 0644 /app/reports/ml/machine_failure_pipeline.joblib

USER app

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2).read()"

CMD ["uvicorn", "industrial_maintenance.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
