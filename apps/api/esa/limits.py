import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from esa.db import set_tenant_context
from esa.models import File, Run, Tenant

PLAN_DAILY_COST_CEILING_USD: dict[str, float] = {
    "free": 1.0,
    "pro": 25.0,
    "enterprise": 250.0,
}

PLAN_STORAGE_LIMITS: dict[str, dict[str, int]] = {
    "free": {
        "max_file_bytes": 50 * 1024 * 1024,
        "max_storage_bytes": 500 * 1024 * 1024,
        "max_files": 25,
    },
    "pro": {
        "max_file_bytes": 250 * 1024 * 1024,
        "max_storage_bytes": 10 * 1024 * 1024 * 1024,
        "max_files": 500,
    },
    "enterprise": {
        "max_file_bytes": 1024 * 1024 * 1024,
        "max_storage_bytes": 100 * 1024 * 1024 * 1024,
        "max_files": 10000,
    },
}

USER_RUNS_PER_HOUR = 30
USER_MAX_CONCURRENT_RUNS = 2


def get_tenant_plan_storage_limits(db: Session, tenant_id: uuid.UUID) -> dict[str, int]:
    tenant = db.scalars(select(Tenant).where(Tenant.id == tenant_id)).first()
    plan = tenant.plan if tenant else "free"
    return PLAN_STORAGE_LIMITS.get(plan, PLAN_STORAGE_LIMITS["free"])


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
    plan = tenant.plan if tenant else "free"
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
