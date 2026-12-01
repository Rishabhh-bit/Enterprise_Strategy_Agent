# ESA Open Questions

Questions and blockers recorded during implementation.

---

## T1.1: Docker unavailable — resolved with Homebrew services
- **Date**: 2026-11-30
- **Resolution**: User approved installing `postgresql@18`, `pgvector`, `redis`, and `minio` via Homebrew. `infra/compose.yaml` is preserved for Docker environments, and `Makefile` `up`/`down` targets fall back to `brew services` when `docker` is not installed.

## T4.5: Google Drive OAuth credentials unavailable
- **Date**: 2026-11-30
- **Issue**: Live Google Drive API calls require OAuth client credentials / service account keys.
- **Resolution**: Implemented `GoogleDriveConnector` behind the `Connector` interface (`esa/connectors/gdrive.py`) with `map_drive_permissions` and `MockDriveClient` for testing. Live Drive client can be plugged into `DriveClientProtocol` when credentials are supplied.

## T6.4: Stripe billing keys unavailable
- **Date**: 2026-11-30
- **Issue**: Live Stripe checkout/webhook integration requires `STRIPE_API_KEY` and `STRIPE_WEBHOOK_SECRET`.
- **Resolution**: Implemented `BillingProvider` interface (`esa/billing.py`) with `StubBillingProvider` and `StripeBillingProvider` skeleton.
