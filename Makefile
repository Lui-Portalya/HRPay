# HRPay developer entry points. Works on macOS (dev) and the offline Linux target.
SHELL := /bin/bash
BACKEND := backend
FRONTEND := frontend
VENV := $(BACKEND)/.venv
PY := $(VENV)/bin/python
PIP := $(VENV)/bin/pip

.PHONY: help setup setup-offline verify-env dev api web migrate openapi-check \
        lint typecheck test test-backend test-frontend e2e ci openapi bundle \
        pg-start pg-stop pg-test clean

help:
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}{printf "  %-16s %s\n",$$1,$$2}'

setup: ## Create venv, install backend + frontend deps (needs a package mirror)
	python3.12 -m venv $(VENV)
	$(PIP) install -q -r $(BACKEND)/requirements.lock
	$(PIP) install -q "pytest>=8" "pytest-cov>=5" "httpx>=0.27" "ruff>=0.5" "mypy>=1.10"
	cd $(FRONTEND) && npm ci

setup-offline: ## Install from ./vendor (built by `make bundle`); no network needed
	scripts/offline-install.sh

verify-env: ## Check tool versions, ports, browser, DB tools
	scripts/verify-env.sh

migrate: ## Apply DB migrations (SQLite by default)
	cd $(BACKEND) && .venv/bin/alembic upgrade head

seed: ## Load fake test companies/users/employees (idempotent; refuses production)
	cd $(BACKEND) && .venv/bin/alembic upgrade head && .venv/bin/python -m app.seed

seed-reset: ## Wipe the dev database and reload the fake data
	cd $(BACKEND) && .venv/bin/alembic upgrade head && .venv/bin/python -m app.seed --reset

api: ## Run the API on :8000
	cd $(BACKEND) && .venv/bin/alembic upgrade head && .venv/bin/uvicorn app.main:app --reload --port 8000

web: ## Run the web app on :3000
	cd $(FRONTEND) && npm run dev

dev: ## API + web together in a tmux session (or run `make api` / `make web` in two shells)
	scripts/dev.sh

lint: ## ruff + eslint
	cd $(BACKEND) && .venv/bin/ruff check . && .venv/bin/ruff format --check .
	cd $(FRONTEND) && npx eslint src tests

typecheck: ## mypy + tsc
	cd $(BACKEND) && .venv/bin/mypy app
	cd $(FRONTEND) && npx tsc --noEmit

test-backend: ## pytest (set HRPAY_TEST_DATABASE_URL to run on PostgreSQL)
	cd $(BACKEND) && .venv/bin/pytest

test-frontend: ## Vitest
	cd $(FRONTEND) && npx vitest run

test: test-backend test-frontend ## All unit tests

e2e: ## Playwright (starts its own API on :8100 and web on :3100)
	cd $(FRONTEND) && npx playwright test

openapi: ## Regenerate the API schema + TypeScript types
	cd $(BACKEND) && .venv/bin/python ../scripts/export_openapi.py ../frontend/openapi.json
	cd $(FRONTEND) && npx openapi-typescript openapi.json -o src/lib/api/schema.d.ts

openapi-check: ## Fail if the committed TS types are stale
	cd $(BACKEND) && .venv/bin/python ../scripts/export_openapi.py /tmp/hrpay-openapi.json
	diff -q /tmp/hrpay-openapi.json $(FRONTEND)/openapi.json

ci: lint typecheck openapi-check test e2e ## Everything a CI server would run

pg-start: ## Start a project-local PostgreSQL (no root, unix socket + port 54329)
	scripts/pg-start.sh

pg-stop: ## Stop the project-local PostgreSQL
	scripts/pg-stop.sh

pg-test: pg-start ## Run the backend suite against PostgreSQL
	cd $(BACKEND) && HRPAY_TEST_DATABASE_URL="postgresql+psycopg://hrpay@127.0.0.1:54329/hrpay_test" .venv/bin/pytest

bundle: ## Build dist-bundle/hrpay-bundle.tar.gz for the offline Linux target
	scripts/bundle.sh

clean:
	rm -rf $(BACKEND)/.pytest_cache $(BACKEND)/.ruff_cache $(BACKEND)/.mypy_cache $(FRONTEND)/.next $(FRONTEND)/.next-e2e $(FRONTEND)/test-results $(FRONTEND)/playwright-report
