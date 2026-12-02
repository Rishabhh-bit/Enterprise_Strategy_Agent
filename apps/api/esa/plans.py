from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel

PlanId = Literal["free", "pro", "enterprise"]
FeatureName = Literal["watches", "export_pdf", "export_pptx", "roles", "audit_log"]


class PlanLimits(BaseModel):
    runs_per_day: int
    llm_budget_usd_month: float
    storage_gb: float
    max_files: int
    max_file_mb: int
    seats: int
    retention_days: int


class PlanFeatures(BaseModel):
    watches: bool
    export_pdf: bool
    export_pptx: bool
    roles: bool
    audit_log: bool


class PlanSpec(BaseModel):
    id: PlanId
    name: str
    price_monthly_usd: int
    limits: PlanLimits
    features: PlanFeatures


# Single source of truth for plan pricing, limits, and feature gates.
# Configurable owner defaults; see docs/UNIT_ECONOMICS.md.
PLANS: dict[PlanId, PlanSpec] = {
    "free": PlanSpec(
        id="free",
        name="Free",
        price_monthly_usd=0,
        limits=PlanLimits(
            runs_per_day=20,
            llm_budget_usd_month=5.0,
            storage_gb=0.5,
            max_files=25,
            max_file_mb=50,
            seats=2,
            retention_days=30,
        ),
        features=PlanFeatures(
            watches=False,
            export_pdf=False,
            export_pptx=False,
            roles=False,
            audit_log=False,
        ),
    ),
    "pro": PlanSpec(
        id="pro",
        name="Pro",
        price_monthly_usd=49,
        limits=PlanLimits(
            runs_per_day=250,
            llm_budget_usd_month=75.0,
            storage_gb=10.0,
            max_files=500,
            max_file_mb=250,
            seats=10,
            retention_days=365,
        ),
        features=PlanFeatures(
            watches=True,
            export_pdf=True,
            export_pptx=True,
            roles=True,
            audit_log=True,
        ),
    ),
    "enterprise": PlanSpec(
        id="enterprise",
        name="Enterprise",
        price_monthly_usd=299,
        limits=PlanLimits(
            runs_per_day=2500,
            llm_budget_usd_month=750.0,
            storage_gb=100.0,
            max_files=10000,
            max_file_mb=1024,
            seats=100,
            retention_days=3650,
        ),
        features=PlanFeatures(
            watches=True,
            export_pdf=True,
            export_pptx=True,
            roles=True,
            audit_log=True,
        ),
    ),
}


def effective_plan_id(
    plan: str | None,
    subscription_status: str | None = None,
    grace_period_ends_at: datetime | None = None,
) -> PlanId:
    """Resolve effective plan, honoring 7-day grace period on past_due then falling back to free."""
    pid: PlanId = "pro" if plan == "pro" else ("enterprise" if plan == "enterprise" else "free")
    if pid == "free":
        return "free"
    if subscription_status in (None, "", "active", "trialing"):
        return pid
    if subscription_status in ("past_due", "unpaid") and grace_period_ends_at is not None:
        now = datetime.now(UTC)
        ends = (
            grace_period_ends_at
            if grace_period_ends_at.tzinfo is not None
            else grace_period_ends_at.replace(tzinfo=UTC)
        )
        if ends > now:
            return pid
    return "free"


def get_plan(plan: str | None) -> PlanSpec:
    pid: PlanId = "pro" if plan == "pro" else ("enterprise" if plan == "enterprise" else "free")
    return PLANS[pid]
