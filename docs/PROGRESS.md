# ESA Progress Log

| Task | Date | Changes | Verification |
|------|------|---------|--------------|
| T0.1 | 2026-11-30 | Moved web app to `apps/web/`, renamed to `@esa/web`, created `apps/api/`, `packages/schema/`, `evals/`, `infra/`, `docs/`, `.env.example`, rewrote `README.md`. | `cd apps/web && npm install && npm run build` exited 0. |
| T0.2 | 2026-11-30 | Converted all `.jsx` files to `.tsx`, added `tsconfig.json` with `strict: true`, added `typecheck` script. | `npx tsc --noEmit` and `npm run lint` exited 0. |
| T0.3 | 2026-11-30 | Fixed chart `dataKey` (`churn` -> `value`) & removed unconditional `%` Y-axis formatter, aligned `data-analyst` pill class, added `Research` pill, fixed `Upload.tsx` import order, deduplicated scroll-to-bottom, replaced Google Fonts CDN with `@fontsource` packages. | `npx tsc --noEmit`, `npm run build` exited 0; `grep -r "fonts.googleapis" dist/ src/` returned no matches. |
| T0.4 | 2026-11-30 | Removed all dead controls listed in defect 8 (see checklist below). | `npx tsc --noEmit`, `npm run lint`, `npm run build` exited 0; `grep -r "alert(" apps/web/src/` returned no matches. |
| T0.5 | 2026-11-30 | Added `vitest`, `playwright.config.ts`, `apps/api/pyproject.toml` (`ruff`, `mypy --strict`, `pytest`), `.pre-commit-config.yaml`, and `.github/workflows/ci.yml`. | Web (`npm run lint`, `npm run typecheck`, `npm test`, `npm run build`) and API (`ruff check`, `mypy --strict esa`, `pytest -q`) all exited 0. |
| T1.1 | 2026-11-30 | Created `infra/compose.yaml` (Postgres+pgvector, Redis, MinIO) and `Makefile` (`up`, `down`, `migrate`, `api`, `web`, `test`). Installed and started `postgresql@18`, `pgvector` (0.8.7), `redis`, and `minio` via Homebrew. | `make up` exited 0; `psql` connected and `CREATE EXTENSION IF NOT EXISTS vector` succeeded (`0.8.7`); `redis-cli ping` returned `PONG`. |
| T1.2 | 2026-11-30 | Created FastAPI app (`esa/main.py`, `/healthz`), `pydantic-settings` config (`esa/config.py`), SQLAlchemy models & DB helpers (`esa/models.py`, `esa/db.py`), Alembic setup, and `0001_initial_rls` migration with RLS on tenant tables. | `make migrate` exited 0; `ruff check`, `mypy --strict esa`, and `pytest -q` (3 passed, including `test_rls_tenant_isolation`) all passed. |
| T1.3 | 2026-11-30 | Implemented `DevPasswordProvider` (argon2), `OIDCProvider` stub, JWT access (15m) + rotating refresh (7d) in `httpOnly+Secure+SameSite=Lax` cookies, `/auth/login`, `/auth/logout`, `/me`, `require_role`, and SHA-256 hash-chained `audit_log`. | `ruff check`, `mypy --strict esa`, and `pytest -q` (5 passed: signup/login/failure, cookie flags, 403 role denial, token expiry + rotation) all passed. |
| T1.4 | 2026-11-30 | Implemented `/threads`, `/threads/{id}`, `/threads/{id}/messages`, `/runs/{id}/events` (SSE stub emitting `plan`, `step_*`, `answer`/`caveats`/`trace` blocks, `done`), and `DELETE /runs/{id}` cancellation. | `ruff check`, `mypy --strict esa`, and `pytest -q` (6 passed, including SSE event order and run cancellation tests) all passed. |
| T1.5 | 2026-11-30 | Replaced `localStorage` identity with `/me` via TanStack Query (`useSession`, `useLogin`, `useLogout`), added Vite API proxy, route guards, plain sign-in form, and sign-out. | `npm run lint`, `npm run typecheck`, `npm test`, `npm run build`, and Playwright `e2e/auth.spec.ts` (1 passed) all exited 0. |
| T2.1 | 2026-11-30 | Implemented `apps/api/esa/blocks.py` (`Message`, `Citation`, `Block` union, `validate_block_order`), `scripts/gen_schema.py`, `pnpm gen:schema`, `packages/schema/blocks.{schema.json,ts}`, and CI schema-diff check. | `pnpm gen:schema`, `ruff check`, `mypy --strict esa`, `pytest -q` (8 passed), and `git diff --exit-code packages/schema` all exited 0. |
| T2.2 | 2026-11-30 | Created `styles/tokens.css`, `styles/base.css`, `lib/theme.ts`, `ui/icons.tsx`, updated `Login.css` & `Settings.tsx` with Ledger tokens and theme selector, added `e2e/a11y.spec.ts`. | `npm run lint`, `npm run typecheck`, `npm test`, `npm run build`, and Playwright `@axe-core/playwright` (`light` & `dark` themes, 2 passed) all exited 0. |
| T2.3 | 2026-11-30 | Created `Rail.tsx`, `Shell.tsx`, `Shell.css`, `lib/uiStore.ts` (Zustand), `Watches.tsx`, responsive 3-col / bottom-sheet / top-menu layout, and `e2e/shell.spec.ts`. | `npm run lint`, `npm run typecheck`, `npm test`, `npm run build`, and `e2e/shell.spec.ts` (screenshots at 1440, 1024, 390 saved to `docs/screens/`) all passed. |
| T2.4 | 2026-11-30 | Created Ledger block components (`AnswerBlock`, `FiguresRow`, `Exhibit`, `BriefBlock`, `Caveats`, `Trace`, `Turn`, `assertBlockOrder`) and JSON fixtures in `apps/web/src/fixtures/`. | `npm run lint`, `npm run typecheck`, `npm test` (9 passed, 7 snapshots), and `npm run build` all exited 0. |
| T2.5 | 2026-11-30 | Implemented Observable Plot renderer (`PlotChart.tsx`) for line, bar, pie, scatter, heatmap, funnel, waterfall, and table exhibits with View data toggle and SVG/PNG export. | `npm run lint`, `npm run typecheck`, `npm test` (17 passed, all 7 chart kinds + table + SVG parse), and `npm run build` all exited 0. |
| T2.6 | 2026-11-30 | Implemented `EvidencePanel.tsx` for `query`, `passage`, and `external` citations with focus management and Escape-to-close; wired footnote buttons in `AnswerBlock.tsx` and `Turn.tsx`. | `npm run lint`, `npm run typecheck`, `npm test`, `npm run build`, and Playwright `e2e/evidence.spec.ts` (1 passed) all exited 0. |
| T2.7 | 2026-11-30 | Implemented `Composer.tsx` (`@`, `/`, Enter/Shift+Enter, Esc/Stop, drop target), `lib/runs.ts` SSE client, and wired `Chat.tsx` to T1.4 stub run; simplified `Reports.tsx` to Ledger Briefs view. | `npm run lint`, `npm run typecheck`, `npm test`, `npm run build`, and Playwright `e2e/stream.spec.ts` (1 passed) all exited 0. |

## T0.4 Removed Dead Controls Checklist

- [x] `Chat.tsx`: Removed `attachment-btn` (`<Paperclip />`)
- [x] `Chat.tsx`: Removed `mic-btn` (`<Mic />`)
- [x] `Upload.tsx`: Removed `"Browse Files"` button
- [x] `Upload.tsx`: Removed connection toggle switches (`.connection-toggle`)
- [x] `Upload.tsx`: Removed `"Add New Connection"` button
- [x] `Reports.tsx`: Removed `"Download"` button and `MoreVertical` menu button
- [x] `Topbar.tsx`: Removed `"Export"` button and `alert(...)` handler
- [x] `Settings.tsx`: Removed unread `"Agent Capabilities"` toggles, `"Display & Preferences"` static toggles, and `"Notifications"` / `"Security & SSO"` placeholder sections
- [x] `Sidebar.tsx`: Removed hardcoded `"Recent Chats"` list
