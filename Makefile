# Raccourcis pour environnements POSIX (la CI et le dev Windows utilisent
# scripts/*.ps1 ; ce Makefile couvre les mêmes portes).
.PHONY: install verify test lint dev

install:
	uv sync
	cd apps/web && npm install

lint:
	uv run ruff check .
	uv run mypy
	cd apps/web && npm run lint && npx tsc --noEmit

test:
	uv run pytest
	cd apps/web && npm test -- --run

verify: lint test
	cd apps/web && npm run build

dev:
	uv run --package helixrag-api uvicorn helixrag_api.asgi:app --reload --port 8000
