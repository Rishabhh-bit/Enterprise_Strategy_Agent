import hashlib
import json
import sys
import uuid
from datetime import UTC

from sqlalchemy import asc, select

from esa.db import SessionLocal, set_tenant_context
from esa.models import AuditLog


def verify_audit_chain(tenant_id: uuid.UUID) -> tuple[bool, int]:
    """Recompute SHA-256 hash chain for a tenant's audit_log rows."""
    with SessionLocal() as db:
        set_tenant_context(db, tenant_id)
        rows = db.scalars(
            select(AuditLog)
            .where(AuditLog.tenant_id == tenant_id)
            .order_by(asc(AuditLog.at), asc(AuditLog.id))
        ).all()

    prev = "0" * 64
    for r in rows:
        if r.prev_hash != prev:
            return False, len(rows)
        canonical = json.dumps(
            {
                "id": str(r.id),
                "tenant_id": str(r.tenant_id),
                "actor": r.actor,
                "action": r.action,
                "target": r.target,
                "at": r.at.astimezone(UTC).isoformat(),
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        expected = hashlib.sha256(f"{prev}{canonical}".encode()).hexdigest()
        if r.hash != expected:
            return False, len(rows)
        prev = r.hash
    return True, len(rows)


def main() -> None:
    args = sys.argv[1:]
    if len(args) >= 3 and args[0] == "audit" and args[1] == "verify":
        tid = uuid.UUID(args[2])
        ok, count = verify_audit_chain(tid)
        print(f"audit verify tenant={tid}: {'OK' if ok else 'FAILED'} ({count} rows)")
        sys.exit(0 if ok else 1)
    print("Usage: esa audit verify <tenant_id>", file=sys.stderr)
    sys.exit(2)


if __name__ == "__main__":
    main()
