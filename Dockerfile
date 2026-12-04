# syntax=docker/dockerfile:1
# ---- stage 1: build the React UI ----
FROM node:22-slim AS ui
WORKDIR /ui
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---- stage 2: the runtime image (Python only; no Node, no build tools) ----
FROM python:3.12-slim AS app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
COPY requirements.txt ./
RUN pip install -r requirements.txt
COPY app ./app
COPY migrations ./migrations
COPY alembic.ini ./
COPY scripts ./scripts
COPY static ./static
COPY --from=ui /ui/dist ./frontend/dist

# GIT_SHA lets /api/health report which build is live (the deploy smoke test checks it).
ARG GIT_SHA=unknown
ENV QF_RELEASE=${GIT_SHA} QF_LOG_FORMAT=json QF_COOKIE_SECURE=1 QF_AUTO_MIGRATE=0 PORT=8000
# Secrets (ANTHROPIC_API_KEY, database URL, tokens) are NEVER baked into the image: pass them at run time.

RUN useradd --system --uid 10001 --no-create-home questforge && mkdir /data && chown questforge /data
USER questforge
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 CMD ["python", "scripts/healthcheck.py"]
# --proxy-headers only trusts forwarded headers from FORWARDED_ALLOW_IPS (default 127.0.0.1).
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --no-server-header"]
