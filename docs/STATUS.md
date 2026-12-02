# ESA Product Status (`docs/STATUS.md`)

Honest status per task (`Done` / `Partial` / `Not started`). A task is `Done` only when its `docs/proof/<task-id>.md` exists with exact commands and raw unedited output.

## Phase 0: Stop the Bleeding
| Task | Status | Proof / Notes |
|---|---|---|
| P0.1 Test isolation | Done | [docs/proof/P0.1.md](proof/P0.1.md) (`esa_test` DB + `esa-test` bucket, dev DB unchanged across 2 full runs) |
| P0.2 Tenant isolation & RLS (G1) | Done | [docs/proof/P0.2.md](proof/P0.2.md) (`esa_app` non-superuser role, `relforcerowsecurity=t` on all 12 tenant tables, OpenAPI sweep) |
| P0.3 Production boot guards | Done | [docs/proof/P0.3.md](proof/P0.3.md) (`ESA_ENV=prod` rejects default JWT/S3, stub LLM, insecure cookies, wildcard CORS, missing Stripe keys) |
| P0.4 Remove demo creds & mode-less signup | Done | [docs/proof/P0.4.md](proof/P0.4.md) (`/auth/login` sign-in only, `/auth/signup` separate, no `demo-password` in `dist/`) |
| P0.5 Repo hygiene | Done | [docs/proof/P0.5.md](proof/P0.5.md) (`.vite/` & `test-results/` removed, `STATUS.md` & `README.md` updated, clean clone verified) |

## Phase 1: Make the Brain Real
| Task | Status | Notes |
|---|---|---|
| P1.1 LLM layer (`anthropic`, `openai_compatible`, move stub to `tests/support/`) | Partial | [docs/proof/P1.1.md](proof/P1.1.md) (providers, pricing, backoff, `FakeLLMClient` in `tests/support/`, boot guard pass; live smoke test pending API key or local Ollama) |
| P1.2 Text-to-SQL pipeline (Analyst v2) | Partial | [docs/proof/P1.2.md](proof/P1.2.md) (rich prompt, LIMIT 0 dry-run, 2-retry SQL fix, sanity checks, cannot_answer pass unit tests; Section 6 live eval pending model pull) |
| P1.3 Wire full DAG into chat (G4) | Done | [docs/proof/P1.3.md](proof/P1.3.md) (Search/Research/Analyst/Strategy DAG wired, stub branch removed, `dag.spec.ts` exports PDF & PPTX from UI) |
| P1.4 Ground every number (G3) | Done | [docs/proof/P1.4.md](proof/P1.4.md) (`BriefOption` grounding + `Assumption` tag, reject/retry/fallback, 200-run number audit = 0 violations) |
| P1.5 Real embeddings and reranking | Done | [docs/proof/P1.5.md](proof/P1.5.md) (`FakeEmbeddingProvider` in `tests/support/`, `embedding_model` migration `0007`, live Ollama `nomic-embed-text` 60-question recall@5 >= 85% passed) |
| P1.6 Real cost metering (G6) | Done | [docs/proof/P1.6.md](proof/P1.6.md) (`RunStep.cost_usd`, `Run.cost_usd`, `TraceBlock.cost_usd`, 429 ceiling with upgrade link) |
| P1.7 Strategy quality | Done | [docs/proof/P1.7.md](proof/P1.7.md) (`workspace_context` 500-char field, `BriefOption.cites`, `flips_if` one-click `"Create watch"` link) |

## Phase 2: Data Layer
| Task | Status | Notes |
|---|---|---|
| P2.1 True file metadata | Done | [docs/proof/P2.1.md](proof/P2.1.md) (`row_count`, `col_count`, `page_count`, `sha256`, `version`, `source_kind`; 1M-row CSV test passed) |
| P2.2 Dedupe and versions | Done | [docs/proof/P2.2.md](proof/P2.2.md) (`datasets` table + RLS, 4x dup -> 1 dataset, `data.csv` x2 -> `data` & `data_2` both queryable) |
| P2.3 Ingestion on the worker | Done | [docs/proof/P2.3.md](proof/P2.3.md) (ARQ `ingest_file_job`, `ingest_stage`/`percent`, 200MB CSV DuckDB `peak_rss_mb=518.1 < 1GB`) |
| P2.4–P2.8 | Not started | — |

## Phase 3: Durable Runs
| Task | Status | Notes |
|---|---|---|
| P3.1 Run lifecycle (G5) | Done | [docs/proof/P3.1.md](proof/P3.1.md) (`run_events` + RLS, worker `execute_run_job`, SSE tails `Last-Event-ID`, DB cancel flag, `active_run_id`) |
| P3.2 Limits | Done | [docs/proof/P3.2.md](proof/P3.2.md) (`check_run_limits` only on run creation, 30/hr per user, max 2 concurrent runs) |
| P3.3 Failure UX | Done | [docs/proof/P3.3.md](proof/P3.3.md) (plain outage/timeout/cancelled messages + `Retry` button + partial results stay visible) |
| P3.4 Threads | Done | [docs/proof/P3.4.md](proof/P3.4.md) (`/chat/:threadId?`, rail list + rename/delete, auto-title, Playwright 3-thread reload test) |

## Phase 4: Accounts for Real Customers
| Task | Status | Notes |
|---|---|---|
| P4.1 Email | Partial | [docs/proof/P4.1.md](proof/P4.1.md) (Resend/SMTP/SES providers + 5 templates built & tested; needs live provider key for prod) |
| P4.2 Signup rules | Done | [docs/proof/P4.2.md](proof/P4.2.md) (10+ char + common-password check, anti-enumeration, email verification gate on runs) |
| P4.3 Password reset | Done | [docs/proof/P4.3.md](proof/P4.3.md) (single-use hashed 30-min tokens, revokes sessions on reset) |
| P4.4 Sessions | Done | [docs/proof/P4.4.md](proof/P4.4.md) (`sessions` table + RLS, refresh rotation + reuse detection, Settings `"Sign out of all devices"`) |
| P4.5 Throttling | Partial | [docs/proof/P4.5.md](proof/P4.5.md) (Redis sliding window 5/15m on login/signup/reset, Turnstile wired; needs Turnstile keys for prod) |
| P4.6 CSRF | Done | [docs/proof/P4.6.md](proof/P4.6.md) (`Origin` middleware on state-changing requests, `SameSite=Lax`, `__Host-` prefix in prod) |
| P4.7 Team | Done | [docs/proof/P4.7.md](proof/P4.7.md) (email invites, roles UI, remove member, transfer ownership, audit log viewer) |
| P4.8 Data lifecycle | Done | [docs/proof/P4.8.md](proof/P4.8.md) (`GET /workspace/export` ZIP, 7-day soft delete + purge, per-file chunk/Parquet/S3 purge) |

## Phase 5: Billing and Plans
| Task | Status | Notes |
|---|---|---|
| P5.1 One source of truth | Done | [docs/proof/P5.1.md](proof/P5.1.md) (`esa/plans.py`, `GET /plans`, `limits.py` wired, `docs/UNIT_ECONOMICS.md`) |
| P5.2 Stripe | Partial | [docs/proof/P5.2.md](proof/P5.2.md) (Checkout, Portal, signed webhook + `stripe_events` idempotency, 7-day grace; needs live Stripe keys for CLI test) |
| P5.3 Server-side gating | Done | [docs/proof/P5.3.md](proof/P5.3.md) (`require_feature` / `assert_feature_enabled`, seat/daily/monthly limits, locked UI states) |
| P5.4 Usage page | Done | [docs/proof/P5.4.md](proof/P5.4.md) (`GET /billing/usage`, Settings `Plan and usage` + 80%/100% alert thresholds) |

## Phase 6: Product Experience
| Task | Status | Notes |
|---|---|---|
| P6.1 Landing page (`/`) | Done | [docs/proof/P6.1.md](proof/P6.1.md) (hero, interactive Turn + EvidencePanel, trust section, pricing table, FAQ, footer) |
| P6.2 Public `/pricing`, `/security`, `/terms`, `/privacy`, `/demo` | Done | [docs/proof/P6.2.md](proof/P6.2.md) (public pages + read-only interactive example) |
| P6.3 Ephemeral sample-data demo | Done | [docs/proof/P6.3.md](proof/P6.3.md) (`POST /demo/start`, 24h tenant + 10-run cap, `purge_expired_demo_tenants`) |
| P6.4 Rail & keyboard shortcuts | Done | [docs/proof/P6.4.md](proof/P6.4.md) (workspace name, `g t`, `g s`, `n`, `/`, `?` modal) |
| P6.5 Composer ergonomics | Done | [docs/proof/P6.5.md](proof/P6.5.md) (`@source` chips, file drop, `/brief`, `/chart`, `/compare`, `/watch`, `Ctrl/Cmd+Enter`, 4k cap) |
| P6.6 Suggestions, saved questions & feedback | Done | [docs/proof/P6.6.md](proof/P6.6.md) (`GET /threads/suggestions`, `POST /messages/{id}/feedback`, `/saved-questions`) |
| P6.7 Exhibit CSV export & responsive tables | Done | [docs/proof/P6.7.md](proof/P6.7.md) (`Export CSV`, `overflowX: auto` wrappers) |
| P6.8 Visual & UI audit | Done | [docs/proof/P6.8.md](proof/P6.8.md) (`ui-audit.mjs` 0 violations; 1440px light/dark & 390px light screenshots inspected) |
| P6.9 Realistic sample data | Done | [docs/proof/P6.9.md](proof/P6.9.md) (`scripts/make_sample.py`: 2k accounts, 48k usage rows, churn/tickets/NPS/pricing, 6 multi-page PDFs) |
| P6.10 Full Phase 6 verification | Done | [docs/proof/P6.10.md](proof/P6.10.md) (`ruff`, `mypy --strict`, `116 passed` API tests, `18 passed` vitest, Playwright e2e passed) |

## Phase 7: Ship It
| Task | Status | Notes |
|---|---|---|
| P7.1 Production Dockerfiles & Compose | Done | [docs/proof/P7.1.md](proof/P7.1.md) (`infra/Dockerfile.{api,worker,web}`, `infra/compose.prod.yaml`) |
| P7.2 `.env.prod.example` & boot guards | Done | [docs/proof/P7.2.md](proof/P7.2.md) (`.env.prod.example`, `Settings.validate_prod_settings`) |
| P7.3 One-shot migration service | Done | [docs/proof/P7.3.md](proof/P7.3.md) (`migrate` service running `alembic upgrade head` as `esa_migrator`) |
| P7.4 Edge security (`Caddyfile`) | Done | [docs/proof/P7.4.md](proof/P7.4.md) (HSTS, CSP, `X-Frame-Options`, `/metrics` 404, 52MB body cap) |
| P7.5 Observability & alerting | Done | [docs/proof/P7.5.md](proof/P7.5.md) (JSON logs w/ `tenant_id`, optional Sentry DSN, `docs/OBSERVABILITY.md`) |
| P7.6 Backup & restore roundtrip | Done | [docs/proof/P7.6.md](proof/P7.6.md) (`scripts/backup_pg.sh`, `restore_pg.sh`, verified `0019_demo_feedback_saved` roundtrip) |
| P7.7 CI audit gates | Done | [docs/proof/P7.7.md](proof/P7.7.md) (`npm audit --audit-level=high` & `pip-audit` in `.github/workflows/ci.yml`) |
| P7.8 Single-VM deploy guide | Done | [docs/proof/P7.8.md](proof/P7.8.md) (`docs/DEPLOY.md`) |
| P7.9 Load test script | Done | [docs/proof/P7.9.md](proof/P7.9.md) (`scripts/load_k6.js` 50 VUs) |

## Phase 8: Legal and Trust
| Task | Status | Notes |
|---|---|---|
| P8.1 Legal drafts | Done | [docs/proof/P8.1.md](proof/P8.1.md) (`docs/legal/{TERMS,PRIVACY,SUBPROCESSORS,SECURITY,RETENTION,DPA}.md` marked `DRAFT: needs legal review`) |
| P8.2 LLM data handling & research toggle | Done | [docs/proof/P8.2.md](proof/P8.2.md) (PII redaction in prompts, `disable_external_research` migration `0020`, Settings toggle, `test_privacy_p8.py`) |
| P8.3 Marketing claims table | Done | [docs/proof/P8.3.md](proof/P8.3.md) (`docs/CLAIMS.md`) |
| P8.4 Essential cookies & zero trackers | Done | [docs/proof/P8.4.md](proof/P8.4.md) (zero third-party trackers verified, `118 passed` API + `18 passed` web) |
