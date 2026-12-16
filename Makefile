.PHONY: env install install-models up down logs ps test lint format

env:             ## Create .env with random secrets (keeps an existing one)
	uv run --no-project python infra/scripts/init_env.py

install: env     ## Install everyday dependencies and git hooks
	uv sync
	npm --prefix frontend ci
	uv run pre-commit install

install-models:  ## Also install speech models' libraries (large)
	uv sync --all-packages --all-extras

up: env          ## Build and start every service, wait until healthy
	docker compose up -d --build --wait

down:            ## Stop services (data volumes are kept)
	docker compose down

logs:
	docker compose logs -f --tail=100

ps:
	docker compose ps

test:
	uv run --no-sync pytest -m "not slow"
	npm --prefix frontend test

lint:
	uv run --no-sync ruff check .
	uv run --no-sync ruff format --check .
	uv run --no-sync mypy backend ml
	npm --prefix frontend run lint
	npm --prefix frontend run format:check
	npm --prefix frontend run typecheck

format:
	uv run --no-sync ruff check --fix .
	uv run --no-sync ruff format .
	npm --prefix frontend run format
