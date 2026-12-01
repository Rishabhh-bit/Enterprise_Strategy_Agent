import asyncio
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
from esa.models import File, Message, Run, TableProfile, Thread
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
        profs = db.scalars(
            select(TableProfile).where(
                TableProfile.tenant_id == user.tenant_id, TableProfile.file_id == f.id
            )
        ).all()
        sources.append(
            {
                "id": str(f.id),
                "name": f.name,
                "row_count": len(profs),
                "updated_at": f.created_at.strftime("%Y-%m-%d %H:%M"),
            }
        )
    if ready_files:
        suggestions = [
            "What was overall churn in Q3 2026?",
            "What is total MRR by segment?",
            "How many accounts are on each plan?",
        ]
    return {"sources": list(sources), "suggestions": list(suggestions)}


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
    has_ready_parquet = (
        db.scalars(
            select(File)
            .where(
                File.tenant_id == user.tenant_id,
                File.status == "ready",
                File.parquet_path.is_not(None),
            )
            .limit(1)
        ).first()
        is not None
    )

    async def event_stream() -> AsyncGenerator[str, None]:
        def is_cancelled() -> bool:
            if run_id in _cancelled_runs:
                return True
            with SessionLocal() as check_db:
                set_tenant_context(check_db, tenant_id)
                r = check_db.scalars(select(Run).where(Run.id == run_id)).first()
                return r is not None and r.status == "cancelled"

        if has_ready_parquet:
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
            return

        yield _format_sse(
            "plan",
            {
                "route": {"intents": [{"type": "data_analysis", "confidence": 1.0}]},
                "graph": [
                    {"agent": "router", "deps": []},
                    {"agent": "analyst", "deps": ["router"]},
                ],
            },
        )
        await asyncio.sleep(0)

        if is_cancelled():
            yield _format_sse(
                "error", {"code": "cancelled", "message": "Run cancelled", "retriable": False}
            )
            return

        yield _format_sse("step_start", {"agent": "router", "label": "Routing query"})
        await asyncio.sleep(0)
        yield _format_sse("step_done", {"agent": "router", "ms": 12, "detail": "stub route"})

        if is_cancelled():
            yield _format_sse(
                "error", {"code": "cancelled", "message": "Run cancelled", "retriable": False}
            )
            return

        yield _format_sse("step_start", {"agent": "analyst", "label": "Running stub analysis"})
        await asyncio.sleep(0)
        yield _format_sse(
            "step_done", {"agent": "analyst", "ms": 18, "detail": "stub analysis complete"}
        )

        if is_cancelled():
            yield _format_sse(
                "error", {"code": "cancelled", "message": "Run cancelled", "retriable": False}
            )
            return

        answer_block: dict[str, Any] = {
            "type": "answer",
            "text": "Stub analysis complete. No live data sources are connected yet.",
            "cites": [],
        }
        caveats_block: dict[str, Any] = {
            "type": "caveats",
            "items": ["Stub run: no datasets or documents were queried."],
        }
        trace_block: dict[str, Any] = {
            "type": "trace",
            "steps": [
                {"agent": "router", "ms": 12, "detail": "stub route"},
                {"agent": "analyst", "ms": 18, "detail": "stub analysis complete"},
            ],
            "total_ms": 30,
            "cost_usd": 0.0,
        }

        yield _format_sse("block", answer_block)
        yield _format_sse("block", caveats_block)
        yield _format_sse("block", trace_block)

        assistant_msg_id = uuid.uuid4()
        with SessionLocal() as write_db:
            set_tenant_context(write_db, tenant_id)
            write_db.add(
                Message(
                    id=assistant_msg_id,
                    tenant_id=tenant_id,
                    thread_id=thread_id,
                    role="assistant",
                    blocks=[answer_block, caveats_block, trace_block],
                    citations={},
                )
            )
            r = write_db.scalars(select(Run).where(Run.id == run_id)).first()
            if r is not None:
                r.status = "done"
                r.latency_ms = 30
            write_db.commit()

        yield _format_sse("done", {"message_id": str(assistant_msg_id)})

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
