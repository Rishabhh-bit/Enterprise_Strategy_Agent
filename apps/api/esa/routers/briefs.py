import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from esa.auth import CurrentUser, append_audit_log, get_current_user, require_role
from esa.config import get_settings
from esa.db import get_db, set_tenant_context
from esa.export import export_brief_pdf, export_brief_pptx
from esa.limits import assert_feature_enabled
from esa.models import Export, Message
from esa.storage import ensure_bucket, get_s3_client

router = APIRouter(tags=["briefs"])

_require_exporter = require_role("Owner", "Admin", "Analyst")


@router.post("/briefs/{message_id}/export")
def export_brief(
    message_id: uuid.UUID,
    user: Annotated[CurrentUser, Depends(_require_exporter)],
    db: Annotated[Session, Depends(get_db)],
    format: Literal["pdf", "pptx"] = Query(default="pdf"),
) -> dict[str, str]:
    set_tenant_context(db, user.tenant_id)
    assert_feature_enabled(db, user.tenant_id, "export_pdf" if format == "pdf" else "export_pptx")
    msg = db.scalars(
        select(Message).where(Message.id == message_id, Message.tenant_id == user.tenant_id)
    ).first()
    if msg is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found")

    if format == "pdf":
        data = export_brief_pdf(msg.blocks, msg.citations)
    else:
        data = export_brief_pptx(msg.blocks, msg.citations)

    export_id = uuid.uuid4()
    key = f"{user.tenant_id}/exports/{export_id}.{format}"
    settings = get_settings()
    ensure_bucket()
    get_s3_client().put_object(Bucket=settings.s3_bucket, Key=key, Body=data)

    db.add(
        Export(
            id=export_id,
            tenant_id=user.tenant_id,
            message_id=message_id,
            format=format,
            storage_path=key,
        )
    )
    append_audit_log(
        db=db,
        tenant_id=user.tenant_id,
        actor=user.email,
        action="brief.export",
        target=f"export:{export_id}",
    )
    db.commit()
    return {"export_id": str(export_id), "format": format}


@router.get("/exports/{export_id}")
def download_export(
    export_id: uuid.UUID,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    set_tenant_context(db, user.tenant_id)
    exp = db.scalars(
        select(Export).where(Export.id == export_id, Export.tenant_id == user.tenant_id)
    ).first()
    if exp is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Export not found")

    settings = get_settings()
    obj = get_s3_client().get_object(Bucket=settings.s3_bucket, Key=exp.storage_path)
    data = obj["Body"].read()
    mime = (
        "application/pdf"
        if exp.format == "pdf"
        else "application/vnd.openxmlformats-officedocument.presentationml.presentation"
    )
    return Response(
        content=data,
        media_type=mime,
        headers={"Content-Disposition": f'attachment; filename="brief-{export_id}.{exp.format}"'},
    )


@router.get("/briefs/messages")
def list_brief_messages(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[dict[str, str]]:
    set_tenant_context(db, user.tenant_id)
    msgs = db.scalars(
        select(Message)
        .where(Message.tenant_id == user.tenant_id, Message.role == "assistant")
        .order_by(desc(Message.created_at))
    ).all()
    items: list[dict[str, str]] = []
    for m in msgs:
        for b in m.blocks:
            if isinstance(b, dict) and b.get("type") == "brief":
                items.append(
                    {
                        "message_id": str(m.id),
                        "decision": str(b.get("decision", "")),
                        "recommendation": str(b.get("recommendation", "")),
                        "created_at": m.created_at.isoformat(),
                    }
                )
    return items


@router.get("/briefs")
def list_exports(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[dict[str, str]]:
    set_tenant_context(db, user.tenant_id)
    rows = db.scalars(
        select(Export)
        .where(Export.tenant_id == user.tenant_id)
        .order_by(desc(Export.created_at))
    ).all()
    return [
        {
            "id": str(e.id),
            "message_id": str(e.message_id),
            "format": e.format,
            "created_at": e.created_at.isoformat(),
        }
        for e in rows
    ]
