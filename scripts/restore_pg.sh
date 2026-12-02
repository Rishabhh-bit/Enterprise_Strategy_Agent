#!/usr/bin/env bash
set -euo pipefail

# Usage: DATABASE_URL="postgresql://..." ./scripts/restore_pg.sh <dump_file>
DUMP_FILE="${1:?Usage: restore_pg.sh <dump_file>}"
DB_URL="${DATABASE_URL:?DATABASE_URL is required}"
DB_URL="${DB_URL/postgresql+psycopg:\/\//postgresql://}"

if [[ ! -f "$DUMP_FILE" ]]; then
  echo "Dump file not found: $DUMP_FILE" >&2
  exit 1
fi

pg_restore --clean --if-exists --no-owner --no-privileges --dbname="$DB_URL" "$DUMP_FILE"
echo "Restore complete from: $DUMP_FILE"
