# Observability & Alerting (`docs/OBSERVABILITY.md`)

## Structured Logging
- Every HTTP request emits a single JSON line from `esa.observability.observability_middleware`:
  `{"request_id": "...", "tenant_id": "...", "method": "...", "path": "...", "status": 200, "ms": 12.34}`
- `X-Request-Id` is propagated or generated on every response.
- **No PII or payload logging**: document text, SQL query rows, and secrets are never logged.

## Prometheus Metrics (`/metrics`)
- Internal-only endpoint (`Caddyfile` returns `404` on `/metrics` externally).
- Metrics exported:
  - `esa_http_requests_total{method,path,status}`
  - `esa_http_request_duration_ms_sum`
  - `esa_http_request_duration_ms_count`

## Error Tracking
- Set `ESA_SENTRY_DSN` in `.env.prod` and install `sentry-sdk` to capture unhandled API/worker exceptions (`init_observability`).

## Recommended Alert Rules
1. **API 5xx rate > 2% for 5m**: page on-call.
2. **Median request latency > 2,000ms for 5m**: investigate DB/LLM latency.
3. **Worker queue depth / failed ARQ jobs > 5 in 10m**: inspect worker logs and Redis health.
4. **Disk usage > 80% on pgdata or miniodata**: expand volume or prune expired exports/demo tenants.
