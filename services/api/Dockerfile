FROM python:3.15-slim AS base

WORKDIR /app

# Install system deps for psycopg2 and argon2
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential libpq-dev curl \
    && rm -rf /var/lib/apt/lists/*

# Install Python deps (separate layer for caching)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy source
COPY . .
RUN python -m compileall -q .  # starts faster on small servers

# Non-root user for production safety
RUN useradd -m appuser && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

# Health check — liveness probe
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:${PORT:-8000}/health || exit 1

# Settings: PORT (8000) and WEB_CONCURRENCY, the number of workers (2)
CMD ["python", "serve.py"]
