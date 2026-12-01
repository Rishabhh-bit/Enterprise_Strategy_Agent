import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from esa.db import set_tenant_context
from esa.models import Run, Tenant

PLAN_DAILY_COST_CEILING_USD: dict[str, float] = {
    "free": 1.0,
    "pro": 25.0,
    "enterprise": 250.0,
}

USER_RUNS_PER_HOUR = 30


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
    db: Session, tenant_id: uuid.UUID, estimated_cost_usd: float = 0.0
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
    recent_runs = db.scalar(
        select(func.count(Run.id)).where(
            Run.tenant_id == tenant_id,
            Run.created_at >= hour_ago,
        )
    )
    if int(recent_runs or 0) >= USER_RUNS_PER_HOUR:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded: maximum {USER_RUNS_PER_HOUR} runs per hour.",
        )
