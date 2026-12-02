import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from esa.auth import CurrentUser, get_current_user, require_role
from esa.db import get_db, set_tenant_context
from esa.limits import assert_feature_enabled
from esa.models import Watch
from esa.notifications import EmailNotifier

router = APIRouter(tags=["watches"])

_require_writer = require_role("Owner", "Admin", "Analyst")


class WatchCreate(BaseModel):
    question: str
    schedule: str = "0 9 * * *"
    threshold: dict[str, Any] = {}


class WatchPatch(BaseModel):
    active: bool | None = None
    schedule: str | None = None
    threshold: dict[str, Any] | None = None


class WatchOut(BaseModel):
    id: str
    question: str
    schedule: str
    threshold: dict[str, Any]
    last_value: dict[str, Any] | None
    active: bool


def evaluate_threshold(
    scalars: dict[str, Any],
    threshold: dict[str, Any],
) -> tuple[bool, float | None]:
    """Compare a scalar field against threshold {field, op: gt|lt|gte|lte, value}."""
    field = str(threshold.get("field", ""))
    op = str(threshold.get("op", "gt"))
    target_raw = threshold.get("value")
    if not field or target_raw is None or field not in scalars:
        return False, None
    actual = float(scalars[field])
    target = float(target_raw)
    if op == "gt":
        return actual > target, actual
    if op == "gte":
        return actual >= target, actual
    if op == "lt":
        return actual < target, actual
    if op == "lte":
        return actual <= target, actual
    return False, actual


def check_watch_and_notify(
    watch: Watch,
    scalars: dict[str, Any],
    recipient_email: str,
    notifier: EmailNotifier,
) -> bool:
    crossed, actual = evaluate_threshold(scalars, watch.threshold)
    watch.last_value = {
        "scalars": scalars,
        "crossed": crossed,
        "actual": actual,
    }
    if crossed:
        notifier.send(
            to=recipient_email,
            subject=f"ESA Watch Triggered: {watch.question[:60]}",
            body=f"Watch '{watch.question}' crossed threshold {watch.threshold} (actual={actual}).",
        )
    return crossed


@router.get("/watches", response_model=list[WatchOut])
def list_watches(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[WatchOut]:
    set_tenant_context(db, user.tenant_id)
    rows = db.scalars(select(Watch).where(Watch.tenant_id == user.tenant_id)).all()
    return [
        WatchOut(
            id=str(w.id),
            question=w.question,
            schedule=w.schedule,
            threshold=w.threshold,
            last_value=w.last_value,
            active=w.active,
        )
        for w in rows
    ]


@router.post("/watches", response_model=WatchOut, status_code=status.HTTP_201_CREATED)
def create_watch(
    body: WatchCreate,
    user: Annotated[CurrentUser, Depends(_require_writer)],
    db: Annotated[Session, Depends(get_db)],
) -> WatchOut:
    set_tenant_context(db, user.tenant_id)
    assert_feature_enabled(db, user.tenant_id, "watches")
    w = Watch(
        id=uuid.uuid4(),
        tenant_id=user.tenant_id,
        user_id=user.id,
        question=body.question.strip(),
        schedule=body.schedule,
        threshold=body.threshold,
        active=True,
    )
    db.add(w)
    db.commit()
    db.refresh(w)
    return WatchOut(
        id=str(w.id),
        question=w.question,
        schedule=w.schedule,
        threshold=w.threshold,
        last_value=w.last_value,
        active=w.active,
    )


@router.patch("/watches/{watch_id}", response_model=WatchOut)
def patch_watch(
    watch_id: uuid.UUID,
    body: WatchPatch,
    user: Annotated[CurrentUser, Depends(_require_writer)],
    db: Annotated[Session, Depends(get_db)],
) -> WatchOut:
    set_tenant_context(db, user.tenant_id)
    w = db.scalars(
        select(Watch).where(Watch.id == watch_id, Watch.tenant_id == user.tenant_id)
    ).first()
    if w is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Watch not found")
    if body.active is not None:
        w.active = body.active
    if body.schedule is not None:
        w.schedule = body.schedule
    if body.threshold is not None:
        w.threshold = body.threshold
    db.commit()
    db.refresh(w)
    return WatchOut(
        id=str(w.id),
        question=w.question,
        schedule=w.schedule,
        threshold=w.threshold,
        last_value=w.last_value,
        active=w.active,
    )


@router.delete("/watches/{watch_id}")
def delete_watch(
    watch_id: uuid.UUID,
    user: Annotated[CurrentUser, Depends(_require_writer)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, bool]:
    set_tenant_context(db, user.tenant_id)
    w = db.scalars(
        select(Watch).where(Watch.id == watch_id, Watch.tenant_id == user.tenant_id)
    ).first()
    if w is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Watch not found")
    db.delete(w)
    db.commit()
    return {"ok": True}
