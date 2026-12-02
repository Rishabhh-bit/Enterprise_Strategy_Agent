import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from esa.auth import CurrentUser, get_current_user
from esa.db import get_db, set_tenant_context
from esa.models import File, Run, Tenant, User
from esa.plans import FeatureName, effective_plan_id, get_plan

PLAN_DAILY_COST_CEILING_USD: dict[str, float] = {
    "free": 1.0,
    "pro": 25.0,
    "enterprise": 250.0,
}

USER_RUNS_PER_HOUR = 30
USER_MAX_CONCURRENT_RUNS = 2


def _effective_tenant_plan(db: Session, tenant_id: uuid.UUID) -> str:
    tenant = db.scalars(select(Tenant).where(Tenant.id == tenant_id)).first()
    if tenant is None:
        return "free"
    return effective_plan_id(
        tenant.plan,
        tenant.subscription_status,
        tenant.grace_period_ends_at,
    )


def assert_feature_enabled(db: Session, tenant_id: uuid.UUID, feature: FeatureName) -> None:
    set_tenant_context(db, tenant_id)
    plan_id = _effective_tenant_plan(db, tenant_id)
    spec = get_plan(plan_id)
    if not getattr(spec.features, feature):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Feature '{feature}' requires a Pro or Enterprise plan. Upgrade at /settings.",
        )


def require_feature(feature: FeatureName) -> Callable[..., CurrentUser]:
    def _dep(
        user: Annotated[CurrentUser, Depends(get_current_user)],
        db: Annotated[Session, Depends(get_db)],
    ) -> CurrentUser:
        assert_feature_enabled(db, user.tenant_id, feature)
        return user

    return _dep


def check_seat_limit(db: Session, tenant_id: uuid.UUID) -> None:
    set_tenant_context(db, tenant_id)
    spec = get_plan(_effective_tenant_plan(db, tenant_id))
    seats_used = db.scalar(select(func.count(User.id)).where(User.tenant_id == tenant_id))
    if int(seats_used or 0) >= spec.limits.seats:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Plan seat limit reached ({spec.limits.seats} seats). Upgrade at /settings.",
        )


def get_tenant_plan_storage_limits(db: Session, tenant_id: uuid.UUID) -> dict[str, int]:
    spec = get_plan(_effective_tenant_plan(db, tenant_id))
    return {
        "max_file_bytes": spec.limits.max_file_mb * 1024 * 1024,
        "max_storage_bytes": int(spec.limits.storage_gb * 1024 * 1024 * 1024),
        "max_files": spec.limits.max_files,
    }


def check_upload_limits(db: Session, tenant_id: uuid.UUID, new_bytes: int) -> None:
    set_tenant_context(db, tenant_id)
    limits = get_tenant_plan_storage_limits(db, tenant_id)
    if new_bytes > limits["max_file_bytes"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File exceeds plan max file size of {limits['max_file_bytes']} bytes.",
        )

    file_count, total_bytes = db.execute(
        select(func.count(File.id), func.coalesce(func.sum(File.bytes), 0)).where(
            File.tenant_id == tenant_id,
            File.status != "error",
        )
    ).one()

    if int(file_count or 0) >= limits["max_files"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Plan file quota reached ({limits['max_files']} files).",
        )
    if int(total_bytes or 0) + new_bytes > limits["max_storage_bytes"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Plan storage quota of {limits['max_storage_bytes']} bytes exceeded.",
        )


def get_tenant_daily_cost(db: Session, tenant_id: uuid.UUID) -> float:
    set_tenant_context(db, tenant_id)
    since = datetime.now(UTC) - timedelta(days=1)
    total = db.scalar(
        select(func.coalesce(func.sum(Run.cost_usd), 0.0)).where(
            Run.tenant_id == tenant_id,
            Run.created_at >= since,
        )
    )
    return float(total or 0.0)


def check_run_limits(
    db: Session,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID | None = None,
    estimated_cost_usd: float = 0.0,
) -> None:
    tenant = db.scalars(select(Tenant).where(Tenant.id == tenant_id)).first()
    if tenant is not None and tenant.demo_expires_at is not None:
        demo_runs = int(
            db.scalar(select(func.count(Run.id)).where(Run.tenant_id == tenant_id)) or 0
        )
        if demo_runs >= 10:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Demo workspace is limited to 10 runs. Sign up for a full workspace.",
            )

    plan = _effective_tenant_plan(db, tenant_id)
    spec = get_plan(plan)
    ceiling = PLAN_DAILY_COST_CEILING_USD.get(plan, 1.0)
    spent = get_tenant_daily_cost(db, tenant_id)
    if spent + estimated_cost_usd >= ceiling:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                f"Daily cost ceiling of ${ceiling:.2f} for plan '{plan}' reached "
                f"(spent ${spent:.2f}). Upgrade your plan at /settings."
            ),
        )

    month_ago = datetime.now(UTC) - timedelta(days=30)
    monthly_spend = float(
        db.scalar(
            select(func.coalesce(func.sum(Run.cost_usd), 0.0)).where(
                Run.tenant_id == tenant_id,
                Run.created_at >= month_ago,
            )
        )
        or 0.0
    )
    if monthly_spend + estimated_cost_usd >= spec.limits.llm_budget_usd_month:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                f"Monthly LLM budget of ${spec.limits.llm_budget_usd_month:.2f} "
                f"for plan '{plan}' reached. Upgrade your plan at /settings."
            ),
        )

    day_ago = datetime.now(UTC) - timedelta(days=1)
    daily_runs = int(
        db.scalar(
            select(func.count(Run.id)).where(
                Run.tenant_id == tenant_id,
                Run.created_at >= day_ago,
            )
        )
        or 0
    )
    if daily_runs >= spec.limits.runs_per_day:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                f"Daily run limit of {spec.limits.runs_per_day} for plan '{plan}' reached. "
                "Upgrade your plan at /settings."
            ),
        )

    hour_ago = datetime.now(UTC) - timedelta(hours=1)
    user_filter = Run.user_id == user_id if user_id is not None else Run.tenant_id == tenant_id
    recent_runs = db.scalar(
        select(func.count(Run.id)).where(
            Run.tenant_id == tenant_id,
            user_filter,
            Run.created_at >= hour_ago,
        )
    )
    if int(recent_runs or 0) >= USER_RUNS_PER_HOUR:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded: maximum {USER_RUNS_PER_HOUR} runs per hour.",
        )

    active_runs = db.scalar(
        select(func.count(Run.id)).where(
            Run.tenant_id == tenant_id,
            user_filter,
            Run.status.in_(("queued", "pending", "running")),
        )
    )
    if int(active_runs or 0) >= USER_MAX_CONCURRENT_RUNS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                f"Concurrency limit exceeded: maximum {USER_MAX_CONCURRENT_RUNS} "
                "concurrent runs per user."
            ),
        )
