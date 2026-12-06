# ==============================================================================
# Stage 1: Build React + TypeScript Frontend SPA
# ==============================================================================
FROM node:20.18-alpine AS frontend-builder

WORKDIR /build/frontend

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/ ./
RUN npm run build

# ==============================================================================
# Stage 2: Production Python Runtime (Gunicorn + Flask + Static SPA)
# ==============================================================================
FROM python:3.12.10-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_ENV=production \
    PRP_AUTH_MODE=proxy \
    PRP_ALLOW_SQLITE_FALLBACK=0 \
    PRP_UPLOADS_DIR=/data/uploads \
    PORT=8000

WORKDIR /app

# Install minimal runtime system dependencies (libpq5 for psycopg2, curl for healthcheck)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    curl \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Create unprivileged application user
RUN groupadd --gid 10001 prp && \
    useradd --uid 10001 --gid prp --shell /bin/bash --create-home prp

# Install Python dependencies
COPY requirements.txt ./
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Copy backend source, Alembic migrations, and operational scripts
COPY alembic.ini main.py ./
COPY app/ ./app/
COPY migrations/ ./migrations/
COPY scripts/ ./scripts/

# Copy compiled frontend SPA bundle from Stage 1
COPY --from=frontend-builder /build/frontend/dist ./frontend/dist

# Normalize line endings (Windows CRLF -> Unix LF) and set permissions
RUN mkdir -p /data/uploads && \
    sed -i 's/\r$//' /app/scripts/*.sh && \
    chmod +x /app/scripts/*.sh && \
    chown -R prp:prp /app /data

USER prp

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/health || exit 1

ENTRYPOINT ["/app/scripts/entrypoint.prod.sh"]
