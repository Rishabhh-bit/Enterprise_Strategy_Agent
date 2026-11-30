# ESA Build Spec Gap Report

Audited against `/Users/rishabhbadgujar/Downloads/ESA_AGENT_BUILD_SPEC.md` (sections 5 and 9).

## 1. Section 5.1 Forbidden Items Audit (Grep Results)

Grep run across `apps/web/src` and `apps/web/index.html`:

- `grep -rn "fonts.googleapis.com" apps/web/src apps/web/index.html` -> **0 matches**
- `grep -rn "alert(" apps/web/src` -> **0 matches**
- `grep -rn -E "recharts|lucide-react" apps/web/src` -> **0 matches** (neither package is in `apps/web/package.json`)
- `grep -rn -E "Sparkles|linear-gradient|radial-gradient|box-shadow|animate|bounce|spinner|agent-pill|Hello,|thinking|analyzing" apps/web/src` -> **0 matches**
- `grep -rn "!" apps/web/src/pages apps/web/src/components | grep -E "['\"\`][^'\"]*![^'\"]*['\"\`]"` -> **0 matches**
- `grep -rn "border-radius" apps/web/src` -> **8 matches**, all using `border-radius: var(--radius);` where `--radius: 2px` (`<= 4px`):
  - `apps/web/src/styles/base.css:41, 127`
  - `apps/web/src/components/blocks/blocks.css:99`
  - `apps/web/src/components/Shell.css:65`
  - `apps/web/src/components/Composer.css:5, 54`
  - `apps/web/src/pages/Login.css:76, 153`
- `node scripts/ui-audit.mjs` -> `UI audit passed (0 violations).`

### Additional Section 5 / Spec Deviations Found During Inspection

1. **`apps/web/src/pages/Settings.tsx` (Section 5.4 / T6.2)**: Currently displays `Theme`, `Email`, `Role`, and `Tenant ID` (UUID) instead of `Theme`, `Role`, and `Workspace name` (human-readable `tenant_name`).
2. **`apps/web/src/pages/Login.tsx` (Section 9 T1.5)**: Includes a landing layout (`How it works`, `Plans` sections) and `"Try demo workspace"` button (wired to `demo@esa.local` / `demo-password-123` seeded by `scripts/seed_demo.py`).

---

## 2. Task-by-Task Audit (`T0.1` to `T6.7`)

| Task | Status | Evidence (Files & Verified Command Output) |
|---|---|---|
| **T0.1** Monorepo restructure | done | `apps/web/`, `apps/api/`, `packages/schema/`, `evals/`, `infra/`, `docs/`, `README.md`; `@esa/web` in `apps/web/package.json`. Verify: `cd apps/web && npm run build` -> `✓ built in 211ms`. |
| **T0.2** TypeScript strict | done | `apps/web/tsconfig.json`, `.tsx` sources. Verify: `npm run lint && npx tsc --noEmit` -> both exited `0`. |
| **T0.3** Fix known defects (section 2) | done | `@fontsource/{inter-tight,newsreader,jetbrains-mono}` in `apps/web/package.json`; `grep -rn "fonts.googleapis.com" apps/web/src apps/web/index.html` -> 0 matches. |
| **T0.4** Remove dead controls | done | Checklist in `docs/PROGRESS.md:49`; `grep -rn "alert(" apps/web/src` -> 0 matches. |
| **T0.5** Tooling | done | `.github/workflows/ci.yml`, `.pre-commit-config.yaml`, `vitest`, `playwright`, `ruff`, `mypy`, `pytest`. Verify: `ruff check esa tests` -> `All checks passed!`; `mypy --strict esa` -> `Success: no issues found in 47 source files`; `npm test` -> `17 passed`. |
| **T1.1** Infra | done | `infra/compose.yaml`, `Makefile`. Verify: `psql "postgresql://$(whoami)@127.0.0.1:5432/esa" -c "SELECT extname FROM pg_extension WHERE extname = 'vector';"` -> `vector (1 row)`. |
| **T1.2** API skeleton | done | `apps/api/esa/main.py`, Alembic migrations, RLS. Verify: `pytest -q` -> `tests/test_rls.py::test_healthz` & `tests/test_rls.py::test_rls_tenant_isolation` passed (`56 passed`). |
| **T1.3** Auth | done | `apps/api/esa/auth.py`, `apps/api/esa/routers/auth.py`. Verify: `tests/test_auth.py::test_login_signup_and_failure` & `test_role_denial_and_token_expiry` passed. |
| **T1.4** Threads and messages API with stub run | done | `apps/api/esa/routers/threads.py`. Verify: `tests/test_threads.py::test_threads_stub_run_sse_and_cancel` passed. |
| **T1.5** Web: session + data layer | partial | `apps/web/src/lib/auth.ts`, `apps/web/src/App.tsx`, `apps/web/src/pages/Login.tsx`. `smoke.test.tsx` (`1 test`) and `e2e/auth.spec.ts` pass, though `Login.tsx` includes marketing/landing sections (`How it works`, `Plans`) beyond a plain sign-in form; `"Try demo workspace"` is wired to `scripts/seed_demo.py` (`demo@esa.local`). |
| **T2.1** Schema generation | done | `apps/api/esa/blocks.py`, `scripts/gen_schema.py`, `packages/schema/{blocks.schema.json,blocks.ts}`. Verify: `python scripts/gen_schema.py && git diff --exit-code packages/schema` -> `schema up-to-date`. |
| **T2.2** Tokens, fonts, base styles | done | `apps/web/src/styles/tokens.css`, `apps/web/src/styles/base.css`, `@fontsource/*` in `apps/web/src/main.tsx`. Verify: `e2e/a11y.spec.ts` (axe dark & light) passed in Playwright; `npm run build` bundled local `.woff2`/`.woff` fonts. |
| **T2.3** Shell | done | `apps/web/src/components/Rail.tsx`, `Shell.tsx`, `Shell.css` (180px rail, 380px evidence panel, `<1100px` bottom sheet, `<700px` top menu). Verify: `docs/screens/shell-{1440,1024,390}.png` exist from `e2e/shell.spec.ts`. |
| **T2.4** Block components | done | `apps/web/src/components/blocks/{Turn,Question,AnswerBlock,FiguresRow,Caveats,Trace,BriefBlock}.tsx`. Verify: `npm test` -> `src/test/blocks.test.tsx (8 tests)` passed. |
| **T2.5** Exhibit renderer | done | `apps/web/src/components/blocks/{Exhibit,PlotChart}.tsx` using `@observablehq/plot` and `d3` (7 chart kinds + table, View data, SVG/PNG export). Verify: `npm test` -> `src/test/exhibit.test.tsx (8 tests)` passed. |
| **T2.6** Evidence panel | done | `apps/web/src/components/EvidencePanel.tsx`, `PdfPageViewer.tsx`. Verify: `e2e/evidence.spec.ts` & `e2e/passage.spec.ts` implemented and pass against live API. |
| **T2.7** Composer and streaming view | done | `apps/web/src/components/Composer.tsx`, `apps/web/src/pages/Chat.tsx` (`@`, `/`, `Enter`, `Shift+Enter`, `Esc`, monospace trace lines, text `Stop` button). Verify: `e2e/stream.spec.ts` implemented. |
| **T2.8** Empty states and copy audit | done | `apps/web/src/pages/Chat.tsx` (`Workspace` + `Set up`), `scripts/ui-audit.mjs`, `.github/workflows/ci.yml`. Verify: `node scripts/ui-audit.mjs` -> `UI audit passed (0 violations).` |
| **T3.1** File upload and storage | done | `apps/api/esa/routers/files.py`, `apps/web/src/pages/Upload.tsx`. Verify: `e2e/upload.spec.ts` implemented. |
| **T3.2** Ingestion worker (tabular) | done | `apps/api/esa/ingest/` & `tests/test_tabular_ingest.py` (`4 tests`: malformed JSON line, XLSX + PII, persisted error, 1M-row CSV < 10s) passed in `pytest -q`. |
| **T3.3** SQL sandbox | done | `apps/api/esa/sandbox.py` & `tests/test_sandbox.py` (15 attack corpus cases + legitimate queries + preview cap) passed in `pytest -q`. |
| **T3.4** Analyst agent | done | `apps/api/esa/agents/analyst.py`, `apps/api/esa/analytics/`, `evals/golden/sales_saas.yaml`. Verify: `python evals/run.py` -> `{'total': 30, 'passed': 30, 'numeric_accuracy': 1.0, 'citation_validity': 1.0, 'p50_ms': 14.55, 'p95_ms': 18.41}`; `tests/test_analyst_and_evals.py` passed. |
| **T3.5** Grounding | done | `apps/api/esa/grounding.py` & `tests/test_grounding.py` (`4 tests`) passed in `pytest -q`. |
| **T3.6** Router and orchestrator (analysis-only) | done | `apps/api/esa/orchestrator/` & `tests/test_e2e_analysis.py` passed in `pytest -q`. |
| **T3.7** Wire the web app to the real run | done | `apps/web/src/pages/Chat.tsx`, `EvidencePanel.tsx`, `e2e/analyst.spec.ts`. |
| **T3.8** Demo workspace | done | `scripts/seed_demo.py` (`DEMO_EMAIL = "demo@esa.local"`, `DEMO_PASSWORD = "demo-password-123"`). |
| **T4.1** Document ingestion | done | `tests/test_document_ingest.py` (`3 tests`: PDF page numbers, DOCX/PPTX/TXT, chunks + ACL) passed in `pytest -q`. |
| **T4.2** Hybrid retrieval and rerank | done | `apps/api/esa/agents/search.py`, `evals/golden/docs.yaml`. Verify: `tests/test_search_eval.py::test_docs_hybrid_retrieval_recall_at_5` passed in `pytest -q`. |
| **T4.3** Passage citations in UI | done | `apps/web/src/components/PdfPageViewer.tsx` (`pdfjs-dist`), `EvidencePanel.tsx`, `e2e/passage.spec.ts`. |
| **T4.4** ACL enforcement test | done | `tests/test_acl_enforcement.py::test_acl_blocks_restricted_chunk_from_retrieval_and_prompt` passed in `pytest -q`. |
| **T4.5** First connectors | done | `apps/api/esa/connectors/` & `tests/test_connectors.py` (`2 tests`) passed in `pytest -q`. |
| **T5.1** Research agent | done | `apps/api/esa/agents/research.py` & `tests/test_research.py` (`2 tests`) passed in `pytest -q`. |
| **T5.2** Strategy agent and brief | done | `apps/api/esa/agents/strategy.py` & `tests/test_strategy.py` (`2 tests`) passed in `pytest -q`. |
| **T5.3** Full DAG executor | done | `tests/test_dag.py::test_dag_runs_search_and_research_concurrently` passed in `pytest -q`. |
| **T5.4** Brief export | done | `apps/api/esa/routers/briefs.py` & `tests/test_export.py::test_brief_export_pdf_and_pptx` passed in `pytest -q`. |
| **T5.5** Session memory | done | `tests/test_multiturn.py::test_golden_multiturn_session_memory` passed in `pytest -q`. |
| **T6.1** Watches | done | `apps/api/esa/routers/watches.py`, `apps/web/src/pages/Watches.tsx`, `tests/test_watches.py` passed in `pytest -q`. |
| **T6.2** Roles, invitations, workspace settings, audit viewer | partial | Backend permission matrix & audit chain pass (`tests/test_permissions.py`); `apps/api/esa/cli.py` (`audit verify`) exists. Gap: `apps/web/src/pages/Settings.tsx` shows `Email` and `Tenant ID` instead of `Workspace name`, `Role`, and `Theme`. |
| **T6.3** Usage and cost metering | done | `tests/test_limits.py::test_daily_cost_ceiling_blocks_new_runs` passed in `pytest -q`. |
| **T6.4** Billing integration | done | `tests/test_billing.py::test_stub_billing_provider` passed in `pytest -q`. |
| **T6.5** Observability | done | `apps/api/esa/observability.py`, `/metrics`. Verify: `tests/test_observability.py::test_metrics_and_request_id_header` passed in `pytest -q`. |
| **T6.6** Security review checklist | done | `docs/SECURITY.md`. |
| **T6.7** Docs | done | `docs/USER_GUIDE.md`, `docs/DATA_HANDLING.md`, `docs/API_REFERENCE.md`, `docs/openapi.json`, `scripts/gen_openapi.py`. |
