import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from esa.auth import CurrentUser, get_current_user
from esa.db import get_db, set_tenant_context
from esa.models import Message, Result

router = APIRouter(tags=["results"])


@router.get("/results/{result_id}/rows")
def get_result_rows(
    result_id: uuid.UUID,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    set_tenant_context(db, user.tenant_id)
    res = db.scalars(select(Result).where(Result.id == result_id)).first()
    if res is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Result not found")
    rows = res.preview[offset : offset + limit]
    return {
        "result_id": str(res.id),
        "sql": res.sql,
        "row_count": res.row_count,
        "rows": rows,
    }


@router.get("/citations/{citation_id}")
def get_citation(
    citation_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    set_tenant_context(db, user.tenant_id)
    msgs = db.scalars(
        select(Message)
        .where(Message.role == "assistant")
        .order_by(desc(Message.created_at))
        .limit(50)
    ).all()
    for m in msgs:
        if citation_id in m.citations:
            cit: dict[str, Any] = dict(m.citations[citation_id])
            return cit
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Citation not found")
