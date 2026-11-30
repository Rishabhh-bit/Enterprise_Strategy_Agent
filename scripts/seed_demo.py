"""Seed demo workspace with synthetic SaaS datasets and 3 policy PDFs."""
import io
import sys
import uuid
from pathlib import Path

import pyarrow.csv as pacsv
from sqlalchemy import select

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "apps" / "api"))

from esa.auth import DevPasswordProvider  # noqa: E402
from esa.config import get_settings  # noqa: E402
from esa.db import SessionLocal, set_tenant_context  # noqa: E402
from esa.demo_data import build_saas_tables  # noqa: E402
from esa.ingest.documents import ingest_document_file  # noqa: E402
from esa.ingest.tabular import ingest_tabular_file  # noqa: E402
from esa.models import File, Tenant, User  # noqa: E402
from esa.storage import ensure_bucket, get_s3_client  # noqa: E402

DEMO_EMAIL = "demo@esa.local"
DEMO_PASSWORD = "demo-password-123"
DEMO_TENANT_NAME = "Demo SaaS Workspace"


def _build_minimal_pdf(title: str, body: str) -> bytes:
    """Create a valid single-page PDF 1.4 document with embedded text."""
    safe_title = title.replace("(", "\\(").replace(")", "\\)")
    safe_body = body.replace("(", "\\(").replace(")", "\\)")
    stream = (
        f"BT /F1 14 Tf 50 750 Td ({safe_title}) Tj "
        f"/F1 11 Tf 0 -24 Td ({safe_body}) Tj ET"
    ).encode("latin-1")

    objs = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n"
        ),
        (
            f"4 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode("latin-1")
            + stream
            + b"\nendstream\nendobj\n"
        ),
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    ]

    buf = io.BytesIO()
    buf.write(b"%PDF-1.4\n")
    offsets: list[int] = []
    for obj in objs:
        offsets.append(buf.tell())
        buf.write(obj)
    xref_pos = buf.tell()
    buf.write(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("latin-1"))
    for off in offsets:
        buf.write(f"{off:010d} 00000 n \n".encode("latin-1"))
    buf.write(
        (
            f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("latin-1")
    )
    return buf.getvalue()


POLICY_DOCS = [
    (
        "retention_policy.pdf",
        "Customer Retention Policy",
        "Mid-Market accounts with >20% drop in weekly active seats receive proactive CSM outreach within 7 days.",
    ),
    (
        "pricing_guidelines.pdf",
        "Enterprise Pricing Guidelines",
        "Renewal discounts above 10% require VP Finance approval. Starter plan is $200, Growth $800, Scale $2,400.",
    ),
    (
        "security_sla.pdf",
        "Data Security and SLA",
        "All tenant data is isolated via Postgres row-level security and encrypted at rest.",
    ),
]


def seed_demo() -> None:
    settings = get_settings()
    ensure_bucket()
    s3 = get_s3_client()
    ph = DevPasswordProvider()

    with SessionLocal() as db:
        user = db.scalars(select(User).where(User.email == DEMO_EMAIL)).first()
        if user is None:
            tenant_id = uuid.uuid4()
            user_id = uuid.uuid4()
            db.add(Tenant(id=tenant_id, name=DEMO_TENANT_NAME, plan="pro"))
            db.flush()
            set_tenant_context(db, tenant_id)
            user = User(
                id=user_id,
                tenant_id=tenant_id,
                email=DEMO_EMAIL,
                password_hash=ph.hash_password(DEMO_PASSWORD),
                role="Owner",
            )
            db.add(user)
            db.commit()
        else:
            tenant_id = user.tenant_id
            user_id = user.id

        set_tenant_context(db, tenant_id)
        existing_names = {
            f.name for f in db.scalars(select(File)).all()
        }

    # Upload & ingest SaaS tabular datasets
    tabular_ids: list[uuid.UUID] = []
    for name, table in build_saas_tables().items():
        filename = f"{name}.csv"
        if filename in existing_names:
            continue
        sink = io.BytesIO()
        pacsv.write_csv(table, sink)
        csv_bytes = sink.getvalue()

        file_id = uuid.uuid4()
        key = f"{tenant_id}/uploads/{file_id}/{filename}"
        s3.put_object(Bucket=settings.s3_bucket, Key=key, Body=csv_bytes)

        with SessionLocal() as db:
            set_tenant_context(db, tenant_id)
            db.add(
                File(
                    id=file_id,
                    tenant_id=tenant_id,
                    name=filename,
                    mime="text/csv",
                    bytes=len(csv_bytes),
                    status="processing",
                    storage_path=key,
                    uploaded_by=user_id,
                )
            )
            db.commit()
        tabular_ids.append(file_id)

    for fid in tabular_ids:
        ingest_tabular_file(fid, tenant_id)

    # Upload 3 policy PDFs
    for filename, title, body in POLICY_DOCS:
        if filename in existing_names:
            continue
        pdf_bytes = _build_minimal_pdf(title, body)
        file_id = uuid.uuid4()
        key = f"{tenant_id}/uploads/{file_id}/{filename}"
        s3.put_object(Bucket=settings.s3_bucket, Key=key, Body=pdf_bytes)

        with SessionLocal() as db:
            set_tenant_context(db, tenant_id)
            db.add(
                File(
                    id=file_id,
                    tenant_id=tenant_id,
                    name=filename,
                    mime="application/pdf",
                    bytes=len(pdf_bytes),
                    status="processing",
                    storage_path=key,
                    uploaded_by=user_id,
                )
            )
            db.commit()
        ingest_document_file(file_id, tenant_id)

    print(f"Seeded demo workspace for {DEMO_EMAIL} (tenant {tenant_id}).")


if __name__ == "__main__":
    seed_demo()
