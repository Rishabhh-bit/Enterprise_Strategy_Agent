# Enterprise Strategy Agent (ESA)

**Strategy answers you can audit.**

Enterprise Strategy Agent (ESA) is a multi-tenant strategy & business intelligence workspace. Connect spreadsheets, Parquet/CSV/Excel datasets, and PDF/DOCX policy documents, then ask questions in plain English. ESA routes each question through a specialized multi-agent DAG, executes deterministic SQL and vector/keyword retrieval, and returns a structured memo where **every number is computed by code** and **every claim links directly to its underlying evidence**.

---

## Live preview

A static build of the interface (landing, pricing, security, legal, and the interactive evidence demo) is published to GitHub Pages:

**https://rishabhh-bit.github.io/Enterprise_Strategy_Agent/**

This is a preview only. Sign-in, uploads, and live analysis need the FastAPI backend, Postgres, Redis, and object storage, which GitHub Pages cannot run. See [docs/DEPLOY.md](docs/DEPLOY.md) for the full single-VM deployment.

---

## Screenshots

### Landing Page (Light & Dark)
![Landing Page Light](docs/screens/p68-landing-1440-light.png)
![Landing Page Dark](docs/screens/p68-landing-1440-dark.png)

### Interactive Demo & Evidence Drawer
Click any inline citation (`[1]`, `[2]`) to inspect the exact DuckDB SQL query, source rows, or document passage behind a claim.
![Interactive Demo and Evidence Drawer](docs/screens/p68-demo-1440-light.png)

### Workspace Chat, Threads & Decision Briefs
![Workspace Chat and Threads](docs/screens/p34-threads-1440-light.png)

### Data Sources & Ingestion
![Data Sources](docs/screens/p27-sources-1440-light.png)

### Workspace Settings, Team, Billing & Usage
![Settings and Billing](docs/screens/p47-settings-1440-light.png)

---

## Core Capabilities

- **Zero-Hallucination Numeric Grounding**: The LLM emits typed placeholders (e.g., `{sql_1.q3_churn_pct}`) rather than raw numbers. A deterministic resolver fills every metric from DuckDB query results before any answer is rendered, and flags ungrounded options as `Assumption`.
- **Multi-Agent Orchestration DAG**:
  - **Router**: Classifies intent and selects the minimal agent path.
  - **Data Analyst**: Synthesizes DuckDB SQL validated by `sqlglot` (read-only `SELECT` allow-list, dry-run `LIMIT 0`, automatic retry on syntax/schema errors).
  - **Search**: Hybrid `pgvector` semantic + PostgreSQL full-text search over chunked documents with ACL enforcement.
  - **Research**: Optional external context (can be disabled per workspace in Settings).
  - **Strategy**: Synthesizes structured Decision Briefs (`Decision`, `Options`, `Recommendation`, `Risks`, `Would change if` with one-click Watch creation).
- **Rich Exhibits & Exports**: Interactive charts (`View data` toggle) with **Export CSV**, **Export SVG**, **Export PNG**, and full brief exports to **PDF** and **PPTX**.
- **Durable Background Execution**: Long-running ingestion and analysis jobs run on **ARQ + Redis** with live **SSE** streaming (`Last-Event-ID` resume) and cancellation support.
- **Instant Try-It Demo**: Ephemeral 24-hour `Sample Workspace` (`POST /demo/start`) pre-seeded with realistic SaaS data (`accounts.csv`, `pricing.csv`), capped at 10 runs.
- **Team, Auth & Billing**: Email verification, password reset, rotating HttpOnly refresh sessions, RBAC (`Owner`, `Admin`, `Analyst`, `Viewer`), hash-chained audit logs, 7-day soft-delete lifecycle, ZIP workspace export, and Stripe subscriptions (`Free`, `Pro`, `Enterprise`).

---

## Tech Stack

| Layer | Technologies |
| --- | --- |
| **Backend API & Worker** | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, ARQ, Pydantic v2, `uvicorn` |
| **Analytics & Search** | DuckDB, `sqlglot`, PyArrow, `pgvector` + PostgreSQL FTS, `pypdf`, `python-docx`, `python-pptx`, `openpyxl` |
| **LLM & Embeddings** | Anthropic, OpenAI-compatible APIs, or local Ollama (`nomic-embed-text` / `qwen2.5`) |
| **Database, Cache & Storage** | PostgreSQL 16/18 (`pgvector` + Row-Level Security), Redis 7, MinIO / S3 |
| **Frontend** | React 19, TypeScript, Vite, TanStack Query, React Router, PDF.js |
| **Testing & Quality** | `pytest`, `mypy --strict`, `ruff`, `vitest`, `eslint`, Playwright E2E, `pip-audit`, `npm audit` |
| **Production Infra** | Docker Compose (`infra/compose.prod.yaml`), Caddy (TLS, HSTS, CSP), Prometheus `/metrics`, Sentry |

---

## Security & Privacy Architecture

- **Tenant Isolation**: PostgreSQL `FORCE ROW LEVEL SECURITY` (`app.tenant_id`) enforced under the non-superuser `esa_app` database role, plus tenant-scoped S3 object prefixes.
- **CSRF & Sessions**: `Origin` middleware on state-changing requests, `SameSite=Lax` HttpOnly cookies (`__Host-` in production), Argon2id password hashing, and refresh-token reuse detection.
- **LLM Data Boundaries**: PII-flagged columns (`email`, `phone`, `ssn`, `card`) never send sample values or min/max bounds in LLM prompts. Admins can disable external research per workspace.
- **Zero Third-Party Trackers**: Essential session cookies only; no external analytics or ad scripts.

---

## Repository Structure

```text
apps/
  api/                  FastAPI backend, agents, DuckDB/pgvector pipelines, Alembic migrations
  web/                  React + TypeScript + Vite frontend and Playwright E2E tests
packages/
  schema/               Generated JSON Schema & TypeScript types (source: apps/api/esa/blocks.py)
infra/
  compose.yaml          Local dev Postgres+pgvector, Redis, MinIO
  compose.prod.yaml     Production stack (Caddy, API, ARQ worker, one-shot migrate, Postgres, Redis, MinIO)
  Caddyfile             Edge TLS, security headers, and internal-only /metrics block
  Dockerfile.*          Non-root container definitions for API, worker, and web
scripts/
  make_sample.py        Generates realistic SaaS CSVs & multi-page PDFs
  backup_pg.sh          Custom-format pg_dump backup script
  restore_pg.sh         pg_restore script
  load_k6.js            50-VU k6 load test
docs/
  DEPLOY.md             Single-VM production deployment guide
  legal/                Draft Terms, Privacy, Subprocessors, Security, Retention, and DPA
```

---

## Quick Start (Local Development)

### Prerequisites
- **Node.js** 20+
- **Python** 3.12+
- **PostgreSQL** 16+ with `pgvector`, **Redis**, and **MinIO** (via Docker or Homebrew)

### Setup & Run

```bash
cp .env.example .env

# 1. Start Postgres+pgvector, Redis, and MinIO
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

Open **http://localhost:5173** in your browser.

---

## Production Deployment

See [docs/DEPLOY.md](docs/DEPLOY.md) and `.env.prod.example` for single-VM Docker Compose + Caddy deployment.

---

## Running Tests

Tests run against an isolated `esa_test` database and `esa-test` S3 bucket (`ESA_ENV=test`):

```bash
# Backend lint, strict typecheck, and pytest
cd apps/api && .venv/bin/ruff check esa tests && .venv/bin/mypy --strict esa && .venv/bin/pytest -q

# Frontend UI audit, lint, typecheck, and unit tests
node scripts/ui-audit.mjs && cd apps/web && npm run lint && npx tsc --noEmit && npm test

# End-to-end Playwright suite
cd apps/web && npx playwright test
```
