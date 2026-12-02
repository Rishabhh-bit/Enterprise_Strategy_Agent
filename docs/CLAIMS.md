# Marketing Claims Verification (`docs/CLAIMS.md`)

Every factual claim on `/` (`apps/web/src/pages/Landing.tsx`) and `/pricing` (`apps/web/src/pages/Pricing.tsx`) is mapped below to its implementing code path and automated test.

| Surface | Claim | Code Path | Test / Verification |
| --- | --- | --- | --- |
| `/` Hero & Trust | "Every numeric claim is resolved against deterministic DuckDB query results before any answer is shown" (`Draft: ... -> Verified: ... [c1]`) | `apps/api/esa/orchestrator/executor.py`, `apps/api/esa/agents/citation_resolver.py` | `apps/api/tests/test_citation_resolver.py`, `apps/api/tests/test_executor_flow.py` |
| `/` Interactive Example | Decision Brief renders Decision, Options (with Assumption badge), Recommendation, Risks, and Would change if (with Create watch link) + Evidence drawer | `apps/web/src/components/blocks/BriefBlock.tsx`, `apps/web/src/components/EvidencePanel.tsx`, `apps/web/src/pages/Landing.tsx` | `apps/web/src/test/blocks.test.tsx`, `apps/web/e2e/landing_demo.spec.ts` |
| `/` & `/demo` | "Try with sample data (no sign-up)" — ephemeral 24-hour workspace seeded with sample CSVs, capped at 10 runs | `apps/api/esa/routers/demo.py` (`POST /demo/start`, `purge_expired_demo_tenants`), `apps/api/esa/limits.py` | `apps/api/tests/test_demo_and_p6_api.py`, `apps/web/e2e/landing_demo.spec.ts` |
| `/` & `/pricing` | Plan tiers (`Free`, `Starter`, `Team`, `Enterprise`), dataset/storage/seat/question quotas, and Stripe checkout | `apps/api/esa/plans.py`, `apps/api/esa/limits.py`, `apps/api/esa/routers/billing.py` | `apps/api/tests/test_billing.py`, `apps/api/tests/test_limits.py` |
| `/security` | Row-level tenant isolation (`app.tenant_id` RLS), SSRF-safe connectors, no PII sample rows in LLM prompts, optional external research toggle | `apps/api/esa/db.py`, `apps/api/esa/alembic/versions/`, `apps/api/esa/connectors/`, `apps/api/esa/orchestrator/executor.py` | `apps/api/tests/test_rls.py`, `apps/api/tests/test_acl_enforcement.py`, `apps/api/tests/test_privacy_p8.py` |
