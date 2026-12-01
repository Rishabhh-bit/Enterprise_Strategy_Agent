import asyncio
import hashlib
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path

import docx
import pptx
from pypdf import PdfReader
from sqlalchemy import delete, select

from esa.config import get_settings
from esa.datasets import register_dataset_for_file
from esa.db import SessionLocal, set_tenant_context
from esa.embeddings import get_embedding_provider
from esa.models import Chunk, File
from esa.storage import get_s3_client


@dataclass(frozen=True)
class ChunkSpec:
    page: int
    span_start: int
    span_end: int
    text: str


def parse_document(local_path: Path, original_name: str) -> list[tuple[int, str]]:
    """Parse PDF/DOCX/PPTX/TXT into (1-based page_number, text) tuples."""
    ext = Path(original_name).suffix.lower()
    if ext == ".pdf":
        reader = PdfReader(str(local_path))
        return [(idx + 1, page.extract_text() or "") for idx, page in enumerate(reader.pages)]

    if ext == ".docx":
        doc = docx.Document(str(local_path))
        paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        if not paragraphs:
            return [(1, "")]
        # Group into ~1500-char logical pages
        pages: list[tuple[int, str]] = []
        buf: list[str] = []
        buf_len = 0
        page_num = 1
        for p in paragraphs:
            if buf and buf_len + len(p) > 1500:
                pages.append((page_num, "\n".join(buf)))
                page_num += 1
                buf = [p]
                buf_len = len(p)
            else:
                buf.append(p)
                buf_len += len(p)
        if buf:
            pages.append((page_num, "\n".join(buf)))
        return pages

    if ext == ".pptx":
        prs = pptx.Presentation(str(local_path))
        slides: list[tuple[int, str]] = []
        for idx, slide in enumerate(prs.slides, start=1):
            texts: list[str] = []
            for shape in slide.shapes:
                if shape.has_text_frame:
                    texts.append(shape.text_frame.text)
            slides.append((idx, "\n".join(t for t in texts if t.strip())))
        return slides or [(1, "")]

    if ext == ".txt":
        return [(1, local_path.read_text(encoding="utf-8"))]

    raise ValueError(f"Unsupported document format: {ext}")


def chunk_pages(
    pages: list[tuple[int, str]],
    max_chars: int = 800,
    overlap: int = 80,
) -> list[ChunkSpec]:
    """Section/paragraph-aware chunking preserving page and exact character span."""
    chunks: list[ChunkSpec] = []
    for page_num, text in pages:
        if not text.strip():
            continue
        n = len(text)
        start = 0
        while start < n:
            end = min(start + max_chars, n)
            if end < n:
                nl = text.rfind("\n", start + max_chars // 2, end)
                if nl > start:
                    end = nl + 1
                else:
                    sp = text.rfind(" ", start + max_chars // 2, end)
                    if sp > start:
                        end = sp + 1
            snippet = text[start:end].strip()
            if snippet:
                chunks.append(
                    ChunkSpec(page=page_num, span_start=start, span_end=end, text=snippet)
                )
            if end >= n:
                break
            start = max(end - overlap, start + 1)
    return chunks


def ingest_document_file(
    file_id: uuid.UUID,
    tenant_id: uuid.UUID,
    acl_groups: list[str] | None = None,
) -> None:
    settings = get_settings()
    s3 = get_s3_client()
    groups = acl_groups or ["all"]

    with SessionLocal() as db:
        set_tenant_context(db, tenant_id)
        f = db.scalars(select(File).where(File.id == file_id)).first()
        if f is None:
            return
        storage_path = f.storage_path
        original_name = f.name

    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            local_path = Path(tmpdir) / Path(original_name).name
            s3.download_file(settings.s3_bucket, storage_path, str(local_path))
            sha256 = hashlib.sha256(local_path.read_bytes()).hexdigest()

            pages = parse_document(local_path, original_name)
            specs = chunk_pages(pages)

        embedder = get_embedding_provider()
        vectors = asyncio.run(embedder.embed([s.text for s in specs])) if specs else []

        with SessionLocal() as db:
            set_tenant_context(db, tenant_id)
            f = db.scalars(select(File).where(File.id == file_id)).first()
            if f is None:
                return
            db.execute(delete(Chunk).where(Chunk.file_id == file_id))
            for spec, vec in zip(specs, vectors, strict=True):
                db.add(
                    Chunk(
                        id=uuid.uuid4(),
                        tenant_id=tenant_id,
                        file_id=file_id,
                        page=spec.page,
                        span_start=spec.span_start,
                        span_end=spec.span_end,
                        text=spec.text,
                        embedding=vec,
                        embedding_model=embedder.model_name,
                        acl_groups=groups,
                    )
                )
            f.page_count = max((p[0] for p in pages), default=1)
            f.content_sha256 = sha256
            f.source_kind = "document"
            f.status = "ready"
            f.error = None
            reg = register_dataset_for_file(db, tenant_id, f)
            if reg.get("duplicate"):
                f.status = "duplicate"
                f.error = str(reg["message"])
            db.commit()
    except Exception as exc:
        with SessionLocal() as db:
            set_tenant_context(db, tenant_id)
            f = db.scalars(select(File).where(File.id == file_id)).first()
            if f is not None:
                f.status = "error"
                f.error = str(exc)
                db.commit()
