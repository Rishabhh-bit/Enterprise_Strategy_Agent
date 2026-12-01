from __future__ import annotations

import contextlib
import json
import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from esa.config import get_settings
from esa.db import SessionLocal, set_tenant_context
from esa.models import Message, Run, RunEvent
from esa.orchestrator.executor import execute_analysis_run

TERMINAL_EVENTS = {"done", "error", "cancelled"}


def _publish_redis_event(run_id: uuid.UUID, payload: dict[str, Any]) -> None:
    try:
        import redis

        r = redis.Redis.from_url(get_settings().redis_url, socket_connect_timeout=1.0)
        r.publish(f"run:{run_id}:events", json.dumps(payload))
        r.close()
    except Exception:
        return


def append_run_event(
    db: Session,
    tenant_id: uuid.UUID,
    run_id: uuid.UUID,
    seq: int,
    event: str,
    data: dict[str, Any],
) -> None:
    db.add(
        RunEvent(
            tenant_id=tenant_id,
            run_id=run_id,
            seq=seq,
            event=event,
            data=data,
        )
    )
    db.commit()
    _publish_redis_event(run_id, {"seq": seq, "event": event, "data": data})


def is_run_cancelled(tenant_id: uuid.UUID, run_id: uuid.UUID) -> bool:
    with SessionLocal() as db:
        set_tenant_context(db, tenant_id)
        r = db.scalars(select(Run).where(Run.id == run_id)).first()
        return r is not None and (r.cancel_requested or r.status == "cancelled")


def _next_seq(db: Session, run_id: uuid.UUID) -> int:
    max_seq = db.scalar(
        select(func.coalesce(func.max(RunEvent.seq), 0)).where(RunEvent.run_id == run_id)
    )
    return int(max_seq or 0) + 1


async def run_durable_execution(
    run_id: uuid.UUID,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    user_email: str,
    user_role: str,
) -> None:
    """Execute a run in the background/worker, persisting all events to run_events."""
    with SessionLocal() as db:
        set_tenant_context(db, tenant_id)
        run = db.scalars(select(Run).where(Run.id == run_id)).first()
        if run is None:
            return
        if run.status in ("done", "completed"):
            return
        if run.cancel_requested or run.status == "cancelled":
            run.status = "cancelled"
            seq = _next_seq(db, run_id)
            append_run_event(db, tenant_id, run_id, seq, "cancelled", {"message": "Run cancelled."})
            return

        thread_id = uuid.UUID(str(run.route.get("thread_id", "")))
        scope = dict(run.route.get("scope", {}))
        user_msg = db.scalars(select(Message).where(Message.id == run.message_id)).first()
        question = (
            str(user_msg.blocks[0].get("text", ""))
            if user_msg and user_msg.blocks
            else ""
        )
        run.status = "running"
        db.commit()
        seq = _next_seq(db, run_id)

    try:
        async for ev_name, ev_data in execute_analysis_run(
            run_id=run_id,
            thread_id=thread_id,
            tenant_id=tenant_id,
            user_id=user_id,
            user_email=user_email,
            user_role=user_role,
            question=question,
            scope=scope,
            is_cancelled=lambda: is_run_cancelled(tenant_id, run_id),
        ):
            with SessionLocal() as db:
                set_tenant_context(db, tenant_id)
                append_run_event(db, tenant_id, run_id, seq, ev_name, dict(ev_data))
            seq += 1
    except Exception:
        with SessionLocal() as db:
            set_tenant_context(db, tenant_id)
            run = db.scalars(select(Run).where(Run.id == run_id)).first()
            if run is not None and run.status not in ("done", "completed", "cancelled"):
                run.status = "error"
                db.commit()
            with contextlib.suppress(Exception):
                append_run_event(
                    db,
                    tenant_id,
                    run_id,
                    seq,
                    "error",
                    {"message": "Analysis failed due to a model or service error. Please retry."},
                )
