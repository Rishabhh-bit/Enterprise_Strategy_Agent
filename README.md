# Enterprise Strategy Agent (ESA)

**Strategy answers you can audit.**

ESA is a conversational enterprise intelligence tool. Connect spreadsheets, databases and documents, then ask questions in plain language. ESA routes each question to specialist agents (Search, Data Analyst, Research, Strategy), runs real computation, and returns a memo-style answer where every number is computed by code and every claim links to evidence.

## Repository structure

```
apps/
  web/          React (Vite + TypeScript) frontend
  api/          FastAPI backend
packages/
  schema/       Generated JSON Schema and TS types (source of truth: apps/api/esa/blocks.py)
evals/
  golden/       YAML question sets for evaluation
infra/
  compose.yaml  Postgres+pgvector, Redis, MinIO (local dev)
docs/
  STATUS.md     Honest task status (Done / Partial / Not started)
  proof/        Command outputs and screenshots per task
```

## Prerequisites

- Node.js 20+
- Python 3.12+
- PostgreSQL 16+ with `pgvector`, Redis, and MinIO (or Docker / Homebrew)

## Quick start (clean clone)

```bash
cp .env.example .env

# 1. Start Postgres+pgvector, Redis, MinIO
make up

# 2. Install API dependencies & run database migrations (as esa_migrator)
python3.12 -m venv apps/api/.venv
apps/api/.venv/bin/pip install -e "apps/api[dev]"
make migrate

# 3. Install web dependencies
cd apps/web && npm ci && cd ../..

# 4. Run API (terminal 1) and Web (terminal 2)
make api
make web
```

Open `http://localhost:5173`.

## Running tests

Tests run against an isolated `esa_test` database and `esa-test` MinIO bucket (`ESA_ENV=test`):

```bash
make test
cd apps/web && npx playwright test
```
