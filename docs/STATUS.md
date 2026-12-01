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
| P2.4 Data dictionary | Done | [docs/proof/P2.4.md](proof/P2.4.md) (`TableProfile.description`, `Dataset.join_keys`, `PATCH /files/{id}/dictionary`, `c_17` test passed) |
| P2.5 Upload hardening | Done | [docs/proof/P2.5.md](proof/P2.5.md) (`head_object`, magic bytes, ClamAV hook, plan quotas; 4/4 hardening tests passed) |
| P2.6 Generated suggestions | Done | [docs/proof/P2.6.md](proof/P2.6.md) (DuckDB-verified dataset suggestions, `GET /threads/suggestions` dynamic) |
| P2.7 Sources page per 5.3 | Done | [docs/proof/P2.7.md](proof/P2.7.md) (`GET /datasets`, `Preview`/`Describe`/`Replace`/`Delete`/`Retry`, 1440px & 390px light/dark screenshots) |
| P2.8 Remove mock connectors | Done | [docs/proof/P2.8.md](proof/P2.8.md) (`MockDriveClient` removed from product code, `FakeDriveClient` moved to `tests/support/`) |

## Phase 3: Durable Runs
| Task | Status | Notes |
|---|---|---|
| P3.1–P3.4 | Not started | Runs currently execute inside SSE request |

## Phase 4: Accounts for Real Customers
| Task | Status | Notes |
|---|---|---|
| P4.1–P4.8 | Not started | — |

## Phase 5: Billing and Plans
| Task | Status | Notes |
|---|---|---|
| P5.1–P5.4 | Not started | — |

## Phase 6: Product Experience
| Task | Status | Notes |
|---|---|---|
| P6.1–P6.10 | Not started | Ledger shell/blocks exist; marketing/landing, demo, datasets, visual QA pending |

## Phase 7: Ship It
| Task | Status | Notes |
|---|---|---|
| P7.1–P7.9 | Not started | — |

## Phase 8: Legal and Trust
| Task | Status | Notes |
|---|---|---|
| P8.1–P8.4 | Not started | — |
