# Common developer commands. Backend uses uv; frontend uses npm.
SHELL := /bin/bash
BACKEND := cd backend &&
FRONTEND := cd frontend &&

.PHONY: help install up down logs migrate test test-backend test-frontend lint typecheck build \
        ingest-dev ingest-full ingest-incremental embed quality-report bench eval

help:  ## list targets
	@grep -E '^[a-zA-Z_-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-20s %s\n", $$1, $$2}'

install:  ## install backend (with ML extra) and frontend dependencies
	$(BACKEND) uv sync --extra ml
	$(FRONTEND) npm ci

up:  ## start db, api and web with Docker Compose
	docker compose up -d --build

down:  ## stop the Docker stack (data volume is kept)
	docker compose down

logs:
	docker compose logs -f api

migrate:  ## apply database migrations
	$(BACKEND) uv run alembic upgrade head

test: test-backend test-frontend  ## run all tests

test-backend:
	$(BACKEND) uv run pytest

test-frontend:
	$(FRONTEND) npm test

lint:  ## ruff + eslint
	$(BACKEND) uv run ruff check . ../benchmarks && uv run ruff format --check . ../benchmarks
	$(FRONTEND) npm run lint

typecheck:  ## mypy + tsc
	$(BACKEND) uv run mypy app
	$(FRONTEND) npm run typecheck

build:
	$(FRONTEND) npm run build

ingest-dev:  ## small development dataset (~a few thousand trials)
	$(BACKEND) uv run trialgraph ingest dev

ingest-full:  ## full configured ingestion profile
	$(BACKEND) uv run trialgraph ingest full

ingest-incremental:  ## only records updated since the last successful run
	$(BACKEND) uv run trialgraph ingest incremental

embed:  ## generate/refresh embeddings for changed trials
	$(BACKEND) uv run trialgraph embed

quality-report:
	$(BACKEND) uv run trialgraph quality-report

eval:  ## retrieval quality evaluation
	$(BACKEND) uv run python ../benchmarks/run_eval.py

bench:  ## latency benchmark
	$(BACKEND) uv run python ../benchmarks/run_latency.py
