# Two targets from one file:
#   api     FastAPI, light (no speech models)
#   worker  Celery worker with faster-whisper, pyannote and transformers (CPU torch)
FROM python:3.12-slim AS base

# ffmpeg/ffprobe: the API checks uploads with ffprobe; the worker converts audio with ffmpeg.
RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg \
 && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never PATH="/srv/.venv/bin:$PATH" \
    WORK_DIR=/data/work HF_HOME=/data/hf
WORKDIR /srv
RUN useradd --create-home appuser \
 && mkdir -p /data/work /data/hf && chown -R appuser /data

# Dependencies first, so code changes don't reinstall them.
COPY pyproject.toml uv.lock ./
COPY backend/pyproject.toml backend/
COPY ml/pyproject.toml ml/

FROM base AS api
RUN uv sync --frozen --no-dev --no-install-workspace --package sales-intel-backend
COPY ml ml
COPY backend backend
RUN uv sync --frozen --no-dev --package sales-intel-backend
USER appuser
WORKDIR /srv/backend
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn --factory app.main:create_app --host 0.0.0.0 --port 8000"]

FROM base AS worker
RUN uv sync --frozen --no-dev --no-install-workspace --all-packages --extra models
COPY ml ml
COPY backend backend
RUN uv sync --frozen --no-dev --all-packages --extra models
USER appuser
WORKDIR /srv/backend
CMD ["celery", "-A", "app.workers.celery_app", "worker", "--loglevel=info", "--concurrency=1"]
