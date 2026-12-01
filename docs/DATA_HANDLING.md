# ESA Data Handling

## Tenant Isolation
Every tenant-owned table (`users`, `files`, `chunks`, `threads`, `messages`, `runs`, `results`, `exports`, `watches`, `audit_log`) enforces PostgreSQL Row-Level Security (`FORCE ROW LEVEL SECURITY`) bound to `app.tenant_id` per transaction, plus explicit `tenant_id` predicates in queries.

## Object Storage & Tabular Execution
- Uploaded files are stored under tenant-prefixed S3/MinIO keys (`{tenant_id}/uploads/{file_id}/...`).
- Tabular files are converted to Apache Parquet (`{tenant_id}/parquet/{file_id}.parquet`).
- All SQL queries are parsed with `sqlglot` (`SELECT`/`WITH` only), checked against an allow-list of scoped tenant tables, and executed inside an isolated DuckDB instance with `enable_external_access = false`, a 20 s timeout, and a 10,000-row cap.

## PII Detection & Masking
During tabular ingestion, columns matching PII name heuristics or value regexes (email, phone, national ID, payment card) are flagged `is_pii = true`. Non-Admin roles see `[REDACTED]` for `min_value` and `max_value` on PII columns in profile views.

## Grounding & Logging
- Narrative prose uses server-substituted `{{result_id.field}}` placeholders; ungrounded literal numbers are rejected (R1).
- Structured logs record request IDs, routes, status codes, and timings only—never document text, SQL results, or secrets.
- Security-relevant actions append to the SHA-256 hash-chained `audit_log`, verifiable via `esa audit verify <tenant_id>`.
