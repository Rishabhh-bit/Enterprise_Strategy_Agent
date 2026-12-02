#!/usr/bin/env bash
set -euo pipefail

# Usage: DATABASE_URL="postgresql://..." ./scripts/backup_pg.sh [output_dir]
OUT_DIR="${1:-./backups}"
mkdir -p "$OUT_DIR"

DB_URL="${DATABASE_URL:?DATABASE_URL is required}"
DB_URL="${DB_URL/postgresql+psycopg:\/\//postgresql://}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT_FILE="$OUT_DIR/esa_${STAMP}.dump"

pg_dump --format=custom --no-owner --no-privileges --dbname="$DB_URL" --file="$OUT_FILE"
echo "Backup written: $OUT_FILE"
