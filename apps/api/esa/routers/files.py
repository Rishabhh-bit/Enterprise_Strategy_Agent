import asyncio
import uuid
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel
from sqlalchemy import delete, desc, select
from sqlalchemy.orm import Session

from esa.auth import CurrentUser, append_audit_log, get_current_user, require_role
from esa.config import get_settings
from esa.db import SessionLocal, get_db, set_tenant_context
from esa.ingest.documents import ingest_document_file
from esa.ingest.tabular import ingest_tabular_file
from esa.limits import check_upload_limits, get_tenant_plan_storage_limits
from esa.models import Chunk, Dataset, File, TableProfile
from esa.storage import (
    create_presigned_post,
    delete_object,
    get_s3_client,
    get_virus_scanner,
    head_object,
    read_object_prefix,
    validate_magic_bytes,
)

router = APIRouter(tags=["files"])

MAX_UPLOAD_BYTES = 200 * 1024 * 1024

ALLOWED_EXTENSIONS = {".csv", ".xlsx", ".json", ".parquet", ".pdf", ".docx", ".pptx", ".txt"}
ARCHIVE_EXTENSIONS = {".zip", ".tar", ".gz", ".tgz", ".bz2", ".7z", ".rar"}
ALLOWED_MIMES = {
    "text/csv",
    "application/csv",
    "application/vnd.ms-excel",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/json",
    "application/octet-stream",
    "application/parquet",
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "text/plain",
}

_require_writer = require_role("Owner", "Admin", "Analyst")


class UploadUrlRequest(BaseModel):
    name: str
    mime: str
    bytes: int


class UploadUrlResponse(BaseModel):
    file_id: str
    url: str
    fields: dict[str, Any]


class FileSummary(BaseModel):
    id: str
    name: str
    mime: str
    bytes: int
    status: str
    ingest_stage: str | None = None
    ingest_percent: int = 0
    error: str | None
    row_count: int | None = None
    col_count: int | None = None
    page_count: int | None = None
    content_sha256: str | None = None
    version: int = 1
    source_kind: str = "tabular"
    created_at: datetime


class ColumnProfileOut(BaseModel):
    column_name: str
    dtype: str
    null_rate: float
    distinct_count: int
    min_value: str | None
    max_value: str | None
    is_pii: bool
    description: str | None = None


class DictionaryPatchRequest(BaseModel):
    descriptions: dict[str, str]


class FileDetailOut(FileSummary):
    profile: list[ColumnProfileOut]


TABULAR_EXTENSIONS = {".csv", ".xlsx", ".json", ".parquet"}
DOC_EXTENSIONS = {".pdf", ".docx", ".pptx", ".txt"}


async def _process_uploaded_file(
    file_id: uuid.UUID, tenant_id: uuid.UUID, filename: str
) -> None:
    ext = Path(filename).suffix.lower()
    if ext in TABULAR_EXTENSIONS:
        await asyncio.to_thread(ingest_tabular_file, file_id, tenant_id)
        return
    if ext in DOC_EXTENSIONS:
        await asyncio.to_thread(ingest_document_file, file_id, tenant_id)
        return
    await asyncio.sleep(0.1)
    with SessionLocal() as db:
        set_tenant_context(db, tenant_id)
        f = db.scalars(select(File).where(File.id == file_id)).first()
        if f is not None and f.status == "processing":
            f.status = "ready"
            db.commit()


@router.post("/files/upload-url", response_model=UploadUrlResponse)
def request_upload_url(
    body: UploadUrlRequest,
    user: Annotated[CurrentUser, Depends(_require_writer)],
    db: Annotated[Session, Depends(get_db)],
) -> UploadUrlResponse:
    ext = Path(body.name).suffix.lower()
    if ext in ARCHIVE_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Archive files are not permitted",
        )
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file extension: {ext or 'none'}",
        )
    if body.mime not in ALLOWED_MIMES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported MIME type: {body.mime}",
        )
    if body.bytes <= 0 or body.bytes > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File size must be between 1 and {MAX_UPLOAD_BYTES} bytes",
        )

    set_tenant_context(db, user.tenant_id)
    check_upload_limits(db, user.tenant_id, body.bytes)
    file_id = uuid.uuid4()
    safe_name = Path(body.name).name
    storage_key = f"{user.tenant_id}/uploads/{file_id}/{safe_name}"

    limits = get_tenant_plan_storage_limits(db, user.tenant_id)
    max_bytes = min(MAX_UPLOAD_BYTES, limits["max_file_bytes"])
    post = create_presigned_post(storage_key, body.mime, max_bytes)

    db.add(
        File(
            id=file_id,
            tenant_id=user.tenant_id,
            name=safe_name,
            mime=body.mime,
            bytes=body.bytes,
            status="uploaded",
            storage_path=storage_key,
            uploaded_by=user.id,
        )
    )
    append_audit_log(
        db=db,
        tenant_id=user.tenant_id,
        actor=user.email,
        action="file.upload_url",
        target=f"file:{file_id}",
    )
    db.commit()

    return UploadUrlResponse(
        file_id=str(file_id),
        url=str(post["url"]),
        fields=dict(post["fields"]),
    )


@router.post("/files/{file_id}/complete", response_model=FileSummary)
def complete_upload(
    file_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    user: Annotated[CurrentUser, Depends(_require_writer)],
    db: Annotated[Session, Depends(get_db)],
) -> FileSummary:
    set_tenant_context(db, user.tenant_id)
    f = db.scalars(select(File).where(File.id == file_id)).first()
    if f is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found")

    settings = get_settings()
    try:
        actual_bytes = head_object(f.storage_path)
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded object not found in storage",
        ) from exc

    limits = get_tenant_plan_storage_limits(db, user.tenant_id)
    if actual_bytes <= 0 or actual_bytes > f.bytes or actual_bytes > limits["max_file_bytes"]:
        delete_object(f.storage_path)
        f.status = "error"
        f.error = f"Uploaded object size ({actual_bytes} bytes) exceeds allowed limit"
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f.error,
        )
    f.bytes = actual_bytes

    try:
        header = read_object_prefix(f.storage_path, 4096)
        validate_magic_bytes(Path(f.name).suffix.lower(), header)
        get_virus_scanner().scan(settings.s3_bucket, f.storage_path)
    except (FileNotFoundError, ValueError) as exc:
        delete_object(f.storage_path)
        f.status = "error"
        f.error = str(exc)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    f.status = "queued" if settings.esa_use_arq_ingest else "processing"
    f.ingest_stage = "queued"
    f.ingest_percent = 5
    db.commit()
    db.refresh(f)

    if settings.esa_use_arq_ingest:
        from esa.worker import enqueue_ingest_job

        background_tasks.add_task(enqueue_ingest_job, f.id, user.tenant_id, f.name)
    else:
        background_tasks.add_task(_process_uploaded_file, f.id, user.tenant_id, f.name)

    return FileSummary(
        id=str(f.id),
        name=f.name,
        mime=f.mime,
        bytes=f.bytes,
        status=f.status,
        error=f.error,
        row_count=f.row_count,
        col_count=f.col_count,
        page_count=f.page_count,
        content_sha256=f.content_sha256,
        version=f.version,
        source_kind=f.source_kind,
        created_at=f.created_at,
    )


@router.get("/datasets")
def list_datasets(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    set_tenant_context(db, user.tenant_id)
    datasets = db.scalars(
        select(Dataset)
        .where(Dataset.tenant_id == user.tenant_id)
        .order_by(desc(Dataset.updated_at))
    ).all()
    files_by_id = {
        f.id: f
        for f in db.scalars(select(File).where(File.tenant_id == user.tenant_id)).all()
    }
    seen_file_ids: set[uuid.UUID] = set()
    out: list[dict[str, Any]] = []
    for ds in datasets:
        f = files_by_id.get(ds.current_file_id) if ds.current_file_id else None
        if f is not None:
            seen_file_ids.add(f.id)
        out.append(
            {
                "id": str(ds.id),
                "alias": ds.alias,
                "display_name": ds.display_name,
                "current_file_id": str(ds.current_file_id) if ds.current_file_id else None,
                "row_count": f.row_count if f else None,
                "col_count": f.col_count if f else None,
                "page_count": f.page_count if f else None,
                "bytes": f.bytes if f else 0,
                "status": f.status if f else "missing",
                "ingest_stage": f.ingest_stage if f else None,
                "ingest_percent": f.ingest_percent if f else 0,
                "error": f.error if f else None,
                "version": f.version if f else 1,
                "source_kind": f.source_kind if f else "tabular",
                "updated_at": (f.created_at if f else ds.updated_at).isoformat(),
            }
        )
    for f in sorted(files_by_id.values(), key=lambda x: x.created_at, reverse=True):
        if f.id in seen_file_ids or f.status == "duplicate":
            continue
        out.append(
            {
                "id": f"file:{f.id}",
                "alias": "",
                "display_name": f.name,
                "current_file_id": str(f.id),
                "row_count": f.row_count,
                "col_count": f.col_count,
                "page_count": f.page_count,
                "bytes": f.bytes,
                "status": f.status,
                "ingest_stage": f.ingest_stage,
                "ingest_percent": f.ingest_percent,
                "error": f.error,
                "version": f.version,
                "source_kind": f.source_kind,
                "updated_at": f.created_at.isoformat(),
            }
        )
    return out


@router.post("/files/{file_id}/retry", response_model=FileSummary)
def retry_ingest(
    file_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    user: Annotated[CurrentUser, Depends(_require_writer)],
    db: Annotated[Session, Depends(get_db)],
) -> FileSummary:
    return complete_upload(file_id=file_id, background_tasks=background_tasks, user=user, db=db)


@router.get("/files", response_model=list[FileSummary])
def list_files(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[FileSummary]:
    set_tenant_context(db, user.tenant_id)
    rows = db.scalars(
        select(File).where(File.tenant_id == user.tenant_id).order_by(desc(File.created_at))
    ).all()
    return [
        FileSummary(
            id=str(f.id),
            name=f.name,
            mime=f.mime,
            bytes=f.bytes,
            status=f.status,
            error=f.error,
            row_count=f.row_count,
            col_count=f.col_count,
            page_count=f.page_count,
            content_sha256=f.content_sha256,
            version=f.version,
            source_kind=f.source_kind,
            created_at=f.created_at,
        )
        for f in rows
    ]


@router.get("/files/{file_id}", response_model=FileDetailOut)
def get_file(
    file_id: uuid.UUID,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> FileDetailOut:
    set_tenant_context(db, user.tenant_id)
    f = db.scalars(select(File).where(File.id == file_id)).first()
    if f is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found")

    profiles = db.scalars(select(TableProfile).where(TableProfile.file_id == file_id)).all()
    mask_pii = user.role not in ("Owner", "Admin")
    return FileDetailOut(
        id=str(f.id),
        name=f.name,
        mime=f.mime,
        bytes=f.bytes,
        status=f.status,
        error=f.error,
        row_count=f.row_count,
        col_count=f.col_count,
        page_count=f.page_count,
        content_sha256=f.content_sha256,
        version=f.version,
        source_kind=f.source_kind,
        created_at=f.created_at,
        profile=[
            ColumnProfileOut(
                column_name=p.column_name,
                dtype=p.dtype,
                null_rate=p.null_rate,
                distinct_count=p.distinct_count,
                min_value="[REDACTED]" if (p.is_pii and mask_pii) else p.min_value,
                max_value="[REDACTED]" if (p.is_pii and mask_pii) else p.max_value,
                is_pii=p.is_pii,
                description=p.description,
            )
            for p in profiles
        ],
    )


@router.patch("/files/{file_id}/dictionary")
def update_file_dictionary(
    file_id: uuid.UUID,
    body: DictionaryPatchRequest,
    user: Annotated[CurrentUser, Depends(_require_writer)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    set_tenant_context(db, user.tenant_id)
    f = db.scalars(
        select(File).where(File.id == file_id, File.tenant_id == user.tenant_id)
    ).first()
    if f is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found")
    profs = db.scalars(
        select(TableProfile).where(
            TableProfile.tenant_id == user.tenant_id,
            TableProfile.file_id == file_id,
        )
    ).all()
    updated = 0
    for p in profs:
        if p.column_name in body.descriptions:
            p.description = body.descriptions[p.column_name].strip()[:500]
            updated += 1
    db.commit()
    return {"file_id": str(file_id), "updated": updated}


@router.get("/files/{file_id}/content")
def get_file_content(
    file_id: uuid.UUID,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    set_tenant_context(db, user.tenant_id)
    f = db.scalars(select(File).where(File.id == file_id, File.tenant_id == user.tenant_id)).first()
    if f is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found")
    settings = get_settings()
    obj = get_s3_client().get_object(Bucket=settings.s3_bucket, Key=f.storage_path)
    data = obj["Body"].read()
    return Response(content=data, media_type=f.mime)


@router.get("/files/{file_id}/passage")
def get_file_passage(
    file_id: uuid.UUID,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    page: int = Query(default=1, ge=1),
) -> dict[str, Any]:
    set_tenant_context(db, user.tenant_id)
    f = db.scalars(select(File).where(File.id == file_id, File.tenant_id == user.tenant_id)).first()
    if f is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found")
    chunks = db.scalars(
        select(Chunk)
        .where(
            Chunk.file_id == file_id,
            Chunk.tenant_id == user.tenant_id,
            Chunk.page == page,
        )
        .order_by(Chunk.span_start)
    ).all()
    return {
        "file_id": str(file_id),
        "page": page,
        "text": "\n".join(c.text for c in chunks),
    }


@router.delete("/files/{file_id}")
def delete_file(
    file_id: uuid.UUID,
    user: Annotated[CurrentUser, Depends(_require_writer)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, bool]:
    set_tenant_context(db, user.tenant_id)
    f = db.scalars(select(File).where(File.id == file_id)).first()
    if f is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found")

    delete_object(f.storage_path)
    if f.parquet_path:
        delete_object(f.parquet_path)

    db.execute(delete(Chunk).where(Chunk.file_id == file_id))
    db.execute(delete(Dataset).where(Dataset.current_file_id == file_id))
    append_audit_log(
        db=db,
        tenant_id=user.tenant_id,
        actor=user.email,
        action="file.delete",
        target=f"file:{file_id}",
    )
    db.delete(f)
    db.commit()
    return {"ok": True}
