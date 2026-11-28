# BOS developer commands. Run `make help`.
SHELL := /bin/bash
DB_URL ?= postgresql+asyncpg://bos:bos@127.0.0.1:5432/bos
export DATABASE_URL ?= $(DB_URL)
export REDIS_URL ?= redis://127.0.0.1:6379/0
export DEMO_MODE ?= true

.PHONY: help setup db dev stop test lint reset-db up down deploy apk

help:            ## list commands
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-10s %s\n", $$1, $$2}'

setup:           ## install Python dependencies (use a virtualenv)
	cd backend && pip install -r requirements.txt -r requirements-dev.txt

db:              ## start Postgres and Redis in Docker for local work
	docker run -d --name bos-pg -e POSTGRES_USER=bos -e POSTGRES_PASSWORD=bos -e POSTGRES_DB=bos -p 5432:5432 postgres:16-alpine || docker start bos-pg
	docker run -d --name bos-redis -p 6379:6379 redis:7-alpine || docker start bos-redis
	@sleep 3; docker exec bos-pg psql -U bos -c "CREATE DATABASE bos_test" 2>/dev/null || true

dev:             ## run the API with reload; web console at http://localhost:8080/app
	cd backend && alembic upgrade head && uvicorn app.main:app --reload --port 8080

stop:            ## stop a running dev server
	-pkill -f "uvicorn app.main:app"

test:            ## run the backend tests (uses database bos_test)
	cd backend && DATABASE_URL=postgresql+asyncpg://bos:bos@127.0.0.1:5432/bos_test pytest -q

lint:            ## lint the backend
	cd backend && ruff check app tests

reset-db:        ## drop and recreate all tables (local only)
	cd backend && alembic downgrade base && alembic upgrade head
	-redis-cli flushdb

up:              ## run the whole stack in Docker (db, redis, api)
	docker compose up --build

down:            ## stop the Docker stack
	docker compose down

deploy:          ## build and deploy to Cloud Run (see infra/gcp/README)
	bash infra/gcp/04_deploy.sh

apk:             ## build the Android APK against BOS_API
	cd mobile && flutter build apk --release --dart-define=BOS_API=$${BOS_API:?set BOS_API to your Cloud Run URL}
