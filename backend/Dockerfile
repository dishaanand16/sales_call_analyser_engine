FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never PATH="/srv/.venv/bin:$PATH"
WORKDIR /srv

# Dependencies first, so code changes don't reinstall them.
COPY pyproject.toml uv.lock ./
COPY backend/pyproject.toml backend/
COPY ml/pyproject.toml ml/
RUN uv sync --frozen --no-dev --no-install-workspace --package sales-intel-backend

COPY backend backend
RUN uv sync --frozen --no-dev --package sales-intel-backend

RUN useradd --create-home appuser
USER appuser
WORKDIR /srv/backend
EXPOSE 8000
CMD ["uvicorn", "--factory", "app.main:create_app", "--host", "0.0.0.0", "--port", "8000"]
