import asyncio
import json
import uuid
from collections.abc import AsyncGenerator
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from esa.auth import CurrentUser, get_current_user
from esa.config import get_settings
from esa.db import SessionLocal, get_db, set_tenant_context
from esa.limits import check_run_limits
from esa.models import (
    Dataset,
    Feedback,
    File,
    Message,
    Run,
    RunEvent,
    SavedQuestion,
    Thread,
    User,
)
from esa.runs import TERMINAL_EVENTS, run_durable_execution

router = APIRouter(tags=["threads"])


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
    active_run_id: str | None = None


class MessageScope(BaseModel):
    file_ids: list[str] = []


class MessageCreate(BaseModel):
    text: str
    scope: MessageScope | None = None


class RunCreatedOut(BaseModel):
    run_id: str


def _format_sse(event: str, data: dict[str, Any], seq: int | None = None) -> str:
    prefix = f"id: {seq}\n" if seq is not None else ""
    return f"{prefix}event: {event}\ndata: {json.dumps(data)}\n\n"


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
) -> dict[str, Any]:
    set_tenant_context(db, user.tenant_id)
    ready_files = {
        f.id: f
        for f in db.scalars(
            select(File).where(File.tenant_id == user.tenant_id, File.status == "ready")
        ).all()
    }
    datasets = db.scalars(
        select(Dataset)
        .where(Dataset.tenant_id == user.tenant_id)
        .order_by(desc(Dataset.updated_at))
    ).all()

    sources: list[dict[str, object]] = []
    seen_files: set[uuid.UUID] = set()
    for ds in datasets:
        f = ready_files.get(ds.current_file_id) if ds.current_file_id else None
        if f is None:
            continue
        seen_files.add(f.id)
        sources.append(
            {
                "id": str(f.id),
                "dataset_id": str(ds.id),
                "alias": ds.alias,
                "name": ds.display_name,
                "version": f.version,
                "status": f.status,
                "row_count": f.row_count if f.row_count is not None else (f.page_count or 0),
                "col_count": f.col_count,
                "page_count": f.page_count,
                "source_kind": f.source_kind,
                "updated_at": f.created_at.isoformat(),
            }
        )
    for f in sorted(ready_files.values(), key=lambda x: x.created_at, reverse=True):
        if f.id in seen_files:
            continue
        sources.append(
            {
                "id": str(f.id),
                "dataset_id": None,
                "alias": None,
                "name": f.name,
                "version": f.version,
                "status": f.status,
                "row_count": f.row_count if f.row_count is not None else (f.page_count or 0),
                "col_count": f.col_count,
                "page_count": f.page_count,
                "source_kind": f.source_kind,
                "updated_at": f.created_at.isoformat(),
            }
        )

    suggestions: list[str] = []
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
        for f in list(ready_files.values())[:3]:
            suggestions.append(f"Summarize key findings and metrics from {f.name}.")
    return {
        "sources": list(sources[:5]),
        "total_sources": len(sources),
        "suggestions": list(suggestions[:3]),
    }


@router.get("/threads/{thread_id}", response_model=ThreadDetailOut)
def get_thread(
    thread_id: uuid.UUID,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ThreadDetailOut:
    set_tenant_context(db, user.tenant_id)
    thread = db.scalars(select(Thread).where(Thread.id == thread_id)).first()
    if thread is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Thread not found")
    msgs = db.scalars(
        select(Message).where(Message.thread_id == thread_id).order_by(Message.created_at)
    ).all()
    active_run = db.scalars(
        select(Run)
        .join(Message, Run.message_id == Message.id)
        .where(
            Message.thread_id == thread_id,
            Run.status.in_(("queued", "pending", "running")),
        )
        .order_by(desc(Run.created_at))
        .limit(1)
    ).first()
    return ThreadDetailOut(
        id=str(thread.id),
        title=thread.title,
        created_at=thread.created_at,
        updated_at=thread.updated_at,
        active_run_id=str(active_run.id) if active_run is not None else None,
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
    background_tasks: BackgroundTasks,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> RunCreatedOut:
    set_tenant_context(db, user.tenant_id)
    db_user = db.scalars(select(User).where(User.id == user.id)).first()
    if db_user is not None and not db_user.email_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Please verify your email address before running analyses.",
        )
    check_run_limits(db, user.tenant_id, user_id=user.id)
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
        user_id=user.id,
        message_id=user_msg.id,
        route={"thread_id": str(thread.id), "scope": body.scope.model_dump() if body.scope else {}},
        status="queued",
    )
    db.add(run)
    db.commit()

    settings = get_settings()
    if settings.esa_use_arq_runs:
        from esa.worker import enqueue_run_job

        background_tasks.add_task(
            enqueue_run_job, run.id, user.tenant_id, user.id, user.email, user.role
        )
    else:
        background_tasks.add_task(
            run_durable_execution, run.id, user.tenant_id, user.id, user.email, user.role
        )
    return RunCreatedOut(run_id=str(run.id))


@router.get("/runs/{run_id}/events")
async def stream_run_events(
    run_id: uuid.UUID,
    request: Request,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    after_seq: int = 0,
) -> StreamingResponse:
    set_tenant_context(db, user.tenant_id)
    run = db.scalars(select(Run).where(Run.id == run_id)).first()
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")

    last_id_hdr = request.headers.get("last-event-id")
    start_seq = after_seq
    if last_id_hdr and last_id_hdr.isdigit():
        start_seq = max(start_seq, int(last_id_hdr))
    tenant_id = user.tenant_id

    async def event_stream() -> AsyncGenerator[str, None]:
        cursor = start_seq
        while True:
            if await request.is_disconnected():
                break
            with SessionLocal() as poll_db:
                set_tenant_context(poll_db, tenant_id)
                events = poll_db.scalars(
                    select(RunEvent)
                    .where(RunEvent.run_id == run_id, RunEvent.seq > cursor)
                    .order_by(RunEvent.seq)
                ).all()
                r = poll_db.scalars(select(Run).where(Run.id == run_id)).first()
                run_status = r.status if r is not None else "error"

            saw_terminal = False
            for ev in events:
                cursor = ev.seq
                yield _format_sse(ev.event, ev.data, seq=ev.seq)
                if ev.event in TERMINAL_EVENTS:
                    saw_terminal = True
            if saw_terminal:
                break
            if not events and run_status in ("done", "completed", "error", "cancelled"):
                break
            await asyncio.sleep(0.1)

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.delete("/runs/{run_id}")
@router.post("/runs/{run_id}/cancel")
def cancel_run(
    run_id: uuid.UUID,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, bool]:
    set_tenant_context(db, user.tenant_id)
    run = db.scalars(select(Run).where(Run.id == run_id)).first()
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")
    run.cancel_requested = True
    if run.status in ("queued", "pending", "running"):
        run.status = "cancelled"
    db.commit()
    return {"ok": True}


class FeedbackCreate(BaseModel):
    rating: int
    note: str = ""


@router.post("/messages/{message_id}/feedback")
def submit_feedback(
    message_id: uuid.UUID,
    body: FeedbackCreate,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, str]:
    set_tenant_context(db, user.tenant_id)
    msg = db.scalars(select(Message).where(Message.id == message_id)).first()
    if msg is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found")
    rating = 1 if body.rating >= 0 else -1
    fb = Feedback(
        id=uuid.uuid4(),
        tenant_id=user.tenant_id,
        user_id=user.id,
        message_id=message_id,
        rating=rating,
        note=body.note.strip()[:500],
    )
    db.add(fb)
    db.commit()
    return {"id": str(fb.id), "status": "saved"}


class SavedQuestionCreate(BaseModel):
    question: str


@router.get("/saved-questions")
def list_saved_questions(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[dict[str, str]]:
    set_tenant_context(db, user.tenant_id)
    rows = db.scalars(
        select(SavedQuestion)
        .where(SavedQuestion.tenant_id == user.tenant_id)
        .order_by(desc(SavedQuestion.created_at))
        .limit(20)
    ).all()
    return [{"id": str(r.id), "question": r.question} for r in rows]


@router.post("/saved-questions", status_code=status.HTTP_201_CREATED)
def create_saved_question(
    body: SavedQuestionCreate,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, str]:
    set_tenant_context(db, user.tenant_id)
    q = body.question.strip()[:500]
    if not q:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Question required")
    row = SavedQuestion(
        id=uuid.uuid4(),
        tenant_id=user.tenant_id,
        user_id=user.id,
        question=q,
    )
    db.add(row)
    db.commit()
    return {"id": str(row.id), "question": row.question}


@router.delete("/saved-questions/{saved_id}")
def delete_saved_question(
    saved_id: uuid.UUID,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, bool]:
    set_tenant_context(db, user.tenant_id)
    row = db.scalars(select(SavedQuestion).where(SavedQuestion.id == saved_id)).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    db.delete(row)
    db.commit()
    return {"ok": True}
