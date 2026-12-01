import json
import uuid
from collections.abc import AsyncGenerator
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from esa.auth import CurrentUser, get_current_user
from esa.db import SessionLocal, get_db, set_tenant_context
from esa.limits import check_run_limits
from esa.models import Dataset, File, Message, Run, Thread
from esa.orchestrator.executor import execute_analysis_run

router = APIRouter(tags=["threads"])

_cancelled_runs: set[uuid.UUID] = set()


class ThreadCreate(BaseModel):
    title: str = "New thread"


class ThreadPatch(BaseModel):
    title: str


class ThreadOut(BaseModel):
    id: str
    title: str
    created_at: datetime
    updated_at: datetime


class MessageOut(BaseModel):
    id: str
    thread_id: str
    role: str
    blocks: list[dict[str, Any]]
    citations: dict[str, Any]
    created_at: datetime


class ThreadDetailOut(ThreadOut):
    messages: list[MessageOut]


class MessageScope(BaseModel):
    file_ids: list[str] = []


class MessageCreate(BaseModel):
    text: str
    scope: MessageScope | None = None


class RunCreatedOut(BaseModel):
    run_id: str


def _format_sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@router.get("/threads", response_model=list[ThreadOut])
def list_threads(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[ThreadOut]:
    set_tenant_context(db, user.tenant_id)
    rows = db.scalars(select(Thread).order_by(desc(Thread.updated_at))).all()
    return [
        ThreadOut(
            id=str(t.id),
            title=t.title,
            created_at=t.created_at,
            updated_at=t.updated_at,
        )
        for t in rows
    ]


@router.post("/threads", response_model=ThreadOut, status_code=status.HTTP_201_CREATED)
def create_thread(
    body: ThreadCreate,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ThreadOut:
    set_tenant_context(db, user.tenant_id)
    thread = Thread(
        id=uuid.uuid4(),
        tenant_id=user.tenant_id,
        user_id=user.id,
        title=body.title.strip() or "New thread",
    )
    db.add(thread)
    db.commit()
    db.refresh(thread)
    return ThreadOut(
        id=str(thread.id),
        title=thread.title,
        created_at=thread.created_at,
        updated_at=thread.updated_at,
    )


@router.get("/threads/suggestions")
def thread_suggestions(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, list[object]]:
    set_tenant_context(db, user.tenant_id)
    ready_files = db.scalars(
        select(File)
        .where(File.tenant_id == user.tenant_id, File.status == "ready")
        .order_by(desc(File.created_at))
    ).all()
    sources: list[dict[str, object]] = []
    suggestions: list[str] = []
    for f in ready_files:
        sources.append(
            {
                "id": str(f.id),
                "name": f.name,
                "row_count": f.row_count if f.row_count is not None else (f.page_count or 0),
                "col_count": f.col_count,
                "page_count": f.page_count,
                "source_kind": f.source_kind,
                "updated_at": f.created_at.strftime("%Y-%m-%d %H:%M"),
            }
        )
    datasets = db.scalars(
        select(Dataset)
        .where(Dataset.tenant_id == user.tenant_id)
        .order_by(desc(Dataset.updated_at))
    ).all()
    seen_suggestions: set[str] = set()
    for ds in datasets:
        for s in ds.suggestions or []:
            if s not in seen_suggestions:
                seen_suggestions.add(s)
                suggestions.append(s)
            if len(suggestions) >= 3:
                break
        if len(suggestions) >= 3:
            break
    if not suggestions and ready_files:
        for f in ready_files[:3]:
            suggestions.append(f"Summarize key findings and metrics from {f.name}.")
    return {"sources": list(sources), "suggestions": list(suggestions[:3])}


@router.get("/threads/{thread_id}", response_model=ThreadDetailOut)
def get_thread(
    thread_id: uuid.UUID,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ThreadDetailOut:
    set_tenant_context(db, user.tenant_id)
    check_run_limits(db, user.tenant_id)
    thread = db.scalars(select(Thread).where(Thread.id == thread_id)).first()
    if thread is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Thread not found")
    msgs = db.scalars(
        select(Message).where(Message.thread_id == thread_id).order_by(Message.created_at)
    ).all()
    return ThreadDetailOut(
        id=str(thread.id),
        title=thread.title,
        created_at=thread.created_at,
        updated_at=thread.updated_at,
        messages=[
            MessageOut(
                id=str(m.id),
                thread_id=str(m.thread_id),
                role=m.role,
                blocks=m.blocks,
                citations=m.citations,
                created_at=m.created_at,
            )
            for m in msgs
        ],
    )


@router.patch("/threads/{thread_id}", response_model=ThreadOut)
def update_thread(
    thread_id: uuid.UUID,
    body: ThreadPatch,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ThreadOut:
    set_tenant_context(db, user.tenant_id)
    check_run_limits(db, user.tenant_id)
    thread = db.scalars(select(Thread).where(Thread.id == thread_id)).first()
    if thread is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Thread not found")
    thread.title = body.title.strip() or thread.title
    db.commit()
    db.refresh(thread)
    return ThreadOut(
        id=str(thread.id),
        title=thread.title,
        created_at=thread.created_at,
        updated_at=thread.updated_at,
    )


@router.delete("/threads/{thread_id}")
def delete_thread(
    thread_id: uuid.UUID,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, bool]:
    set_tenant_context(db, user.tenant_id)
    check_run_limits(db, user.tenant_id)
    thread = db.scalars(select(Thread).where(Thread.id == thread_id)).first()
    if thread is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Thread not found")
    db.delete(thread)
    db.commit()
    return {"ok": True}


@router.post("/threads/{thread_id}/messages", response_model=RunCreatedOut)
def post_message(
    thread_id: uuid.UUID,
    body: MessageCreate,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> RunCreatedOut:
    set_tenant_context(db, user.tenant_id)
    check_run_limits(db, user.tenant_id)
    thread = db.scalars(select(Thread).where(Thread.id == thread_id)).first()
    if thread is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Thread not found")

    user_msg = Message(
        id=uuid.uuid4(),
        tenant_id=user.tenant_id,
        thread_id=thread.id,
        role="user",
        blocks=[{"type": "answer", "text": body.text, "cites": []}],
        citations={},
    )
    db.add(user_msg)
    db.flush()

    run = Run(
        id=uuid.uuid4(),
        tenant_id=user.tenant_id,
        message_id=user_msg.id,
        route={"thread_id": str(thread.id), "scope": body.scope.model_dump() if body.scope else {}},
        status="pending",
    )
    db.add(run)
    db.commit()
    return RunCreatedOut(run_id=str(run.id))


@router.get("/runs/{run_id}/events")
async def stream_run_events(
    run_id: uuid.UUID,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> StreamingResponse:
    set_tenant_context(db, user.tenant_id)
    run = db.scalars(select(Run).where(Run.id == run_id)).first()
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")

    thread_id_str = str(run.route.get("thread_id", ""))
    thread_id = uuid.UUID(thread_id_str)
    scope = dict(run.route.get("scope", {}))
    tenant_id = user.tenant_id
    user_msg = db.scalars(select(Message).where(Message.id == run.message_id)).first()
    question_text = (
        str(user_msg.blocks[0].get("text", ""))
        if user_msg and user_msg.blocks
        else ""
    )
    async def event_stream() -> AsyncGenerator[str, None]:
        def is_cancelled() -> bool:
            if run_id in _cancelled_runs:
                return True
            with SessionLocal() as check_db:
                set_tenant_context(check_db, tenant_id)
                r = check_db.scalars(select(Run).where(Run.id == run_id)).first()
                return r is not None and r.status == "cancelled"

        async for ev_name, ev_data in execute_analysis_run(
            run_id=run_id,
            thread_id=thread_id,
            tenant_id=tenant_id,
            user_id=user.id,
            user_email=user.email,
            user_role=user.role,
            question=question_text,
            scope=scope,
            is_cancelled=is_cancelled,
        ):
            yield _format_sse(ev_name, ev_data)

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.delete("/runs/{run_id}")
def cancel_run(
    run_id: uuid.UUID,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, bool]:
    set_tenant_context(db, user.tenant_id)
    run = db.scalars(select(Run).where(Run.id == run_id)).first()
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")
    _cancelled_runs.add(run_id)
    run.status = "cancelled"
    db.commit()
    return {"ok": True}
