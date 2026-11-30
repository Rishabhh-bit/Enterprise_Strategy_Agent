# ESA Open Questions

Questions and blockers recorded during implementation.

---

## T1.1: Docker unavailable — resolved with Homebrew services
- **Date**: 2026-11-30
- **Resolution**: User approved installing `postgresql@18`, `pgvector`, `redis`, and `minio` via Homebrew. `infra/compose.yaml` is preserved for Docker environments, and `Makefile` `up`/`down` targets fall back to `brew services` when `docker` is not installed.
