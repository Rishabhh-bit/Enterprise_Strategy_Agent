# Security Overview

> **DRAFT: needs legal review**

1. **Tenant Isolation**: PostgreSQL Row-Level Security (`FORCE ROW LEVEL SECURITY`) with `app.tenant_id` enforced under the non-superuser `esa_app` role; S3 objects are stored under tenant-scoped prefixes.
2. **Authentication & Sessions**: Argon2id password hashing, HttpOnly `SameSite=Lax` (`__Host-` in prod) session cookies, refresh token rotation with reuse detection, and `Origin` CSRF validation.
3. **LLM Data Boundaries**: Deterministic SQL executes locally in DuckDB; numeric claims are resolved from query results rather than generated freely by the LLM. PII-flagged columns never send sample values in prompts.
4. **Network & Edge**: SSRF-safe connector validation, HSTS, strict CSP, and non-root containers.
