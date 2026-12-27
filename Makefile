demo-call:       ## Make a synthetic two-channel test call (Windows text-to-speech)
	uv run --no-sync python infra/scripts/make_demo_call.py infra/demo/call_fleet.json data/demo/call_fleet.wav

analyse:         ## Analyse a call: make analyse AUDIO=path/to/call.wav
	uv run --no-sync python -m sales_ml.run $(AUDIO) --out data/report.json

test-slow:       ## Also run tests that load the speech models
	uv run --no-sync pytest -m slow

.PHONY: env install demo-call analyse test-slow up down logs ps test lint format

env:             ## Create .env with random secrets (keeps an existing one)
	uv run --no-project python infra/scripts/init_env.py

install: env     ## Install all dependencies, including speech models' libraries, and git hooks
	uv sync --all-packages --all-extras
	npm --prefix frontend ci
	uv run pre-commit install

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
