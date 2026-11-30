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
  run.py        Eval harness
infra/
  compose.yaml  Postgres+pgvector, Redis, MinIO (local dev)
docs/
  PROGRESS.md   Build log
  OPEN_QUESTIONS.md
```

## Prerequisites

- Node.js 18+
- Python 3.12+
- Docker and Docker Compose

## Quick start

```bash
# Start infrastructure (Postgres, Redis, MinIO)
make up

# Run the API
make api

# Run the web app
make web
```

### Web app only (no backend)

```bash
cd apps/web
npm install
npm run dev
# Open http://localhost:5173
```

### Run tests

```bash
make test
```

## Environment

Copy `.env.example` and fill in values:

```bash
cp .env.example .env
```

See `.env.example` for all required variables.
