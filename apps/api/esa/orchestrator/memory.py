import uuid

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from esa.db import set_tenant_context
from esa.models import Message


def build_thread_history_summary(
    db: Session,
    tenant_id: uuid.UUID,
    thread_id: uuid.UUID,
    max_turns: int = 6,
) -> str:
    """Summarize the last N turns' block contents for router and agent follow-up context."""
    set_tenant_context(db, tenant_id)
    msgs = list(
        db.scalars(
            select(Message)
            .where(Message.thread_id == thread_id, Message.tenant_id == tenant_id)
            .order_by(desc(Message.created_at))
            .limit(max_turns * 2)
        ).all()
    )
    msgs.reverse()

    lines: list[str] = []
    for m in msgs:
        if not m.blocks:
            continue
        first_text = str(m.blocks[0].get("text", "")).strip()
        if m.role == "user":
            lines.append(f"User: {first_text}")
        else:
            brief = next((b for b in m.blocks if b.get("type") == "brief"), None)
            extra = f" | Brief: {brief.get('decision', '')}" if brief else ""
            lines.append(f"Assistant: {first_text}{extra}")
    return "\n".join(lines)
