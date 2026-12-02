# Single-VM Production Deployment (`docs/DEPLOY.md`)

Target baseline: 1 VM with **4 vCPU, 8 GB RAM, 80 GB SSD** (Ubuntu 24.04 + Docker Engine + Docker Compose v2).

## 1. DNS & Edge
1. Point `A` / `AAAA` records for `app.example.com` to the VM (or proxy through Cloudflare with Full Strict TLS).
2. Open ports `80` and `443` only; keep `5432`, `6379`, `8000`, and `9000` private to the Docker network.

## 2. Configure Environment
```bash
cp .env.prod.example .env.prod
# Fill real secrets: ESA_JWT_SECRET (>= 32 bytes), POSTGRES_PASSWORD,
# S3_ACCESS_KEY, S3_SECRET_KEY, ESA_LLM_API_KEY, STRIPE_*, ESA_RESEND_API_KEY
```

## 3. Start Stack & Run Migrations
```bash
docker compose -f infra/compose.prod.yaml --env-file .env.prod up -d --build
```
The one-shot `migrate` service runs `alembic upgrade head` using `MIGRATOR_DATABASE_URL` (`esa_migrator`), after which `api` and `worker` start as non-root `esa` users using `esa_app`.

## 4. Verify
```bash
curl -fsS https://app.example.com/healthz
# Expect: {"status":"ok"}
curl -i https://app.example.com/metrics
# Expect: 404 (blocked externally by Caddyfile)
```

## 5. Backups
Schedule `./scripts/backup_pg.sh` daily via cron (using a superuser / `BYPASSRLS` role) and sync dumps off-box; restore with `./scripts/restore_pg.sh`.
