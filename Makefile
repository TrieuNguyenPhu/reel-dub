.PHONY: setup lint test format typecheck help

WORKER := workers/video-processor

help:
	@echo "Targets: setup lint test format typecheck"

setup:
	pnpm install
	cd "$(WORKER)" && uv sync --extra dev

lint:
	pnpm lint
	pnpm exec prettier --check .
	cd "$(WORKER)" && uv run ruff check .
	cd "$(WORKER)" && uv run mypy src

test:
	pnpm test
	cd "$(WORKER)" && uv run pytest

format:
	pnpm exec prettier --write .
	cd "$(WORKER)" && uv run ruff format .
	cd "$(WORKER)" && uv run ruff check --fix .

typecheck:
	pnpm typecheck
	cd "$(WORKER)" && uv run mypy src
