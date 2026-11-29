# EvalixAI FastAPI backend — production image
FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Install Node.js runtime for JavaScript code assessment execution
RUN apt-get update && apt-get install -y --no-install-recommends nodejs \
    && rm -rf /var/lib/apt/lists/*

# ---- dependencies ----
COPY requirements.txt .
RUN pip install -r requirements.txt

# ---- application ----
COPY app ./app
COPY scripts ./scripts

# Run as an unprivileged user (and create separate sandboxuser for code runner)
RUN useradd --create-home --uid 10001 appuser \
    && useradd --no-create-home --uid 10002 sandboxuser \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=25s --retries=5 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health/live', timeout=4).status == 200 else 1)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
