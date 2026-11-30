import io
import uuid
from pathlib import Path

import docx
import pptx
from esa.config import get_settings
from esa.db import SessionLocal, set_tenant_context
from esa.ingest.documents import chunk_pages, ingest_document_file, parse_document
from esa.models import Chunk, File, Tenant
from esa.storage import ensure_bucket, get_s3_client
from sqlalchemy import select, text


def _build_multipage_pdf(pages_text: list[str]) -> bytes:
    """Create a valid multi-page PDF 1.4 with distinct text on each page."""
    objs: list[bytes] = []
    # 1: Catalog, 2: Pages, 3: Font
    page_ids = [4 + i * 2 for i in range(len(pages_text))]
    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objs.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")
    objs.append(
        f"2 0 obj\n<< /Type /Pages /Kids [{kids}] /Count {len(pages_text)} >>\nendobj\n".encode(
            "latin-1"
        )
    )
    objs.append(b"3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n")

    for i, text_val in enumerate(pages_text):
        p_id = 4 + i * 2
        c_id = p_id + 1
        safe = text_val.replace("(", "\\(").replace(")", "\\)")
        stream = f"BT /F1 12 Tf 50 750 Td ({safe}) Tj ET".encode("latin-1")
        objs.append(
            (
                f"{p_id} 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                f"/Contents {c_id} 0 R /Resources << /Font << /F1 3 0 R >> >> >>\nendobj\n"
            ).encode("latin-1")
        )
        objs.append(
            f"{c_id} 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode("latin-1")
            + stream
            + b"\nendstream\nendobj\n"
        )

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


def test_pdf_page_numbers_match_source(tmp_path: Path) -> None:
    pdf_path = tmp_path / "policy.pdf"
    pdf_path.write_bytes(
        _build_multipage_pdf(
            [
                "Page one covers retention.",
                "Page two covers pricing tiers.",
                "Page three covers security SLA.",
            ]
        )
    )
    pages = parse_document(pdf_path, "policy.pdf")
    assert [p for p, _ in pages] == [1, 2, 3]
    chunks = chunk_pages(pages)
    assert len(chunks) == 3
    assert chunks[0].page == 1 and "retention" in chunks[0].text
    assert chunks[1].page == 2 and "pricing" in chunks[1].text
    assert chunks[2].page == 3 and "security" in chunks[2].text


def test_docx_pptx_txt_parsing(tmp_path: Path) -> None:
    d_path = tmp_path / "memo.docx"
    d = docx.Document()
    d.add_paragraph("Executive summary for Q3.")
    d.save(d_path)
    assert "Executive summary" in parse_document(d_path, "memo.docx")[0][1]

    p_path = tmp_path / "deck.pptx"
    prs = pptx.Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    if slide.shapes.title:
        slide.shapes.title.text = "Q4 Strategy"
    prs.save(p_path)
    assert "Q4 Strategy" in parse_document(p_path, "deck.pptx")[0][1]

    t_path = tmp_path / "notes.txt"
    t_path.write_text("Plain text note.", encoding="utf-8")
    assert parse_document(t_path, "notes.txt") == [(1, "Plain text note.")]


def test_ingest_document_persists_chunks_with_acl(tmp_path: Path) -> None:
    tenant_id = uuid.uuid4()
    file_id = uuid.uuid4()
    key = f"{tenant_id}/uploads/{file_id}/policy.pdf"

    pdf_path = tmp_path / "policy.pdf"
    pdf_path.write_bytes(_build_multipage_pdf(["Alpha policy page 1.", "Beta policy page 2."]))

    settings = get_settings()
    ensure_bucket()
    get_s3_client().upload_file(str(pdf_path), settings.s3_bucket, key)

    with SessionLocal() as db:
        db.add(Tenant(id=tenant_id, name="DocTest"))
        db.flush()
        set_tenant_context(db, tenant_id)
        db.add(
            File(
                id=file_id,
                tenant_id=tenant_id,
                name="policy.pdf",
                mime="application/pdf",
                bytes=pdf_path.stat().st_size,
                status="processing",
                storage_path=key,
            )
        )
        db.commit()

    try:
        ingest_document_file(file_id, tenant_id, acl_groups=["finance"])
        with SessionLocal() as db:
            set_tenant_context(db, tenant_id)
            chunks = db.scalars(
                select(Chunk).where(Chunk.file_id == file_id).order_by(Chunk.page)
            ).all()
            assert [c.page for c in chunks] == [1, 2]
            assert chunks[0].acl_groups == ["finance"]
    finally:
        with SessionLocal() as db:
            db.execute(text("DELETE FROM tenants WHERE id = :tid"), {"tid": tenant_id})
            db.commit()
