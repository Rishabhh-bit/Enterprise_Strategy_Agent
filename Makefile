.PHONY: up down migrate api web test

up:
	@if command -v docker >/dev/null 2>&1; then \
		docker compose -f infra/compose.yaml up -d --wait; \
	else \
		brew services start postgresql@18 && brew services start redis && brew services start minio; \
	fi

down:
	@if command -v docker >/dev/null 2>&1; then \
		docker compose -f infra/compose.yaml down; \
	else \
		brew services stop minio && brew services stop redis && brew services stop postgresql@18; \
	fi

migrate:
	cd apps/api && .venv/bin/alembic upgrade head

api:
	cd apps/api && .venv/bin/uvicorn esa.main:app --reload --port 8000

web:
	cd apps/web && npm run dev

test:
	cd apps/web && npm run lint && npm run typecheck && npm test
	cd apps/api && .venv/bin/ruff check esa tests && .venv/bin/mypy --strict esa && .venv/bin/pytest -q
