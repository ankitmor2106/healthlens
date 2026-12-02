# HealthLens AI — developer commands
SHELL := /bin/bash
BACKEND := backend
FRONTEND := frontend
UV := uv --directory $(BACKEND)

.PHONY: help install supabase-setup migrate seed ingest dev-api dev-worker dev-web test test-backend test-frontend e2e lint typecheck build eval n8n-build n8n-import docker-up docker-down openapi

help:
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-16s %s\n", $$1, $$2}'

install: ## Install backend (incl. ML + OCR extras) and frontend dependencies
	$(UV) sync --extra ml --extra ocr-paddle
	cd $(FRONTEND) && npm ci

supabase-setup: ## Interactively connect a Supabase project (writes .env)
	$(UV) run python ../scripts/setup_supabase.py

migrate: ## Apply database migrations and RLS policies
	$(UV) run python -m app.core.migrate

seed: ## Seed the knowledge base from committed snapshots (offline, idempotent)
	$(UV) run python -m app.medical_rag.cli seed

ingest: ## Live re-ingestion from approved sources (writes fresh snapshots)
	$(UV) run python -m app.medical_rag.cli ingest --source medlineplus_lab_tests --write-snapshot
	$(UV) run python -m app.medical_rag.cli ingest --source medlineplus_health_topics --write-snapshot
	$(UV) run python -m app.medical_rag.cli ingest --source who_fact_sheets --write-snapshot
	$(UV) run python -m app.medical_rag.cli ingest --source icmr_standard_treatment_workflows --write-snapshot
	$(UV) run python -m app.medical_rag.cli ingest --source indian_official_guidelines --write-snapshot

dev-api: ## Run the API with the embedded worker (http://localhost:8000/docs)
	$(UV) run uvicorn app.main:app --reload --port 8000 --timeout-keep-alive 75

dev-worker: ## Run a standalone worker (set EMBEDDED_WORKER=false for the API)
	$(UV) run python -m app.worker

dev-web: ## Run the Next.js dev server (http://localhost:3000)
	cd $(FRONTEND) && npm run dev

test: test-backend test-frontend ## Run all unit/integration tests

test-backend: ## Backend tests (uses database healthlens_test)
	$(UV) run pytest

test-frontend: ## Frontend unit tests
	cd $(FRONTEND) && npm test

e2e: ## Playwright end-to-end tests (requires API + web running)
	cd $(FRONTEND) && npx playwright test

lint: ## Lint backend and frontend
	$(UV) run ruff check app tests
	cd $(FRONTEND) && npm run lint

typecheck: ## Type-check the frontend
	cd $(FRONTEND) && npx tsc --noEmit

build: ## Production build of the frontend
	cd $(FRONTEND) && npm run build

eval: ## Generate synthetic cases and run all benchmarks
	$(UV) run python ../evaluation/run_benchmarks.py generate
	$(UV) run python ../evaluation/run_benchmarks.py clinical
	$(UV) run python ../evaluation/run_benchmarks.py rag --models BAAI/bge-small-en-v1.5 sentence-transformers/all-MiniLM-L6-v2 BAAI/bge-base-en-v1.5
	$(UV) run python ../evaluation/run_benchmarks.py verification

n8n-build: ## Regenerate n8n workflow JSON
	python3 scripts/build_n8n_workflows.py

n8n-import: ## Import credentials + workflows into the running n8n container
	./scripts/n8n_import.sh

openapi: ## Export the OpenAPI spec to docs/openapi.json
	$(UV) run python -c "from app.main import export_openapi; export_openapi('../docs/openapi.json')"

docker-up: ## Build and start the Docker stack
	docker compose up -d --build

docker-down: ## Stop the Docker stack
	docker compose down
