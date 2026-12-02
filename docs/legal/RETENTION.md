# Data Retention Schedule

> **DRAFT: needs legal review**

| Data Category | Retention Period | Purge Mechanism |
| --- | --- | --- |
| Active workspace files, datasets, threads | Until deleted by Workspace Owner | Immediate per-file purge deletes DB rows, chunks, Parquet, and S3 objects |
| Soft-deleted workspaces | 7-day grace window | Automated purge job permanently removes all tenant rows and S3 prefix |
| Ephemeral demo workspaces | 24 hours | `purge_expired_demo_tenants` removes expired demo tenants and objects |
| Auth & password reset tokens | 30 minutes (reset) / 24 hours (verify) | Single-use `used_at` + expiry check |
| Audit logs | Workspace lifetime (hash-chained) | Purged upon permanent workspace deletion |
