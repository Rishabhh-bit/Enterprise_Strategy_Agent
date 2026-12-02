# Backup and Restore (`docs/BACKUP_RESTORE.md`)

## PostgreSQL Backup
Run daily via cron or systemd timer using a superuser or `BYPASSRLS` role (so all tenants' RLS-protected rows are included):
```bash
DATABASE_URL="postgresql://postgres:<pw>@localhost:5432/esa" ./scripts/backup_pg.sh /var/backups/esa
```
Outputs a compressed custom-format dump (`esa_YYYYMMDDTHHMMSSZ.dump`). Upload dumps off-box to S3/R2 with server-side encryption.

## PostgreSQL Restore
Restore into a target database using the superuser role (so `vector` extension and RLS policies restore cleanly):
```bash
DATABASE_URL="postgresql://postgres:<pw>@localhost:5432/esa_restore" ./scripts/restore_pg.sh /var/backups/esa/esa_20261202T000000Z.dump
```

## Object Storage (S3 / MinIO)
- Enable bucket versioning and lifecycle rules (retain `exports/` for 7 days, purge expired demo tenant prefixes).
- Replicate bucket to a secondary region or daily `rclone sync` to cold object storage.
