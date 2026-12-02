from fastapi import APIRouter

from esa.plans import PLANS, PlanSpec

router = APIRouter(tags=["billing"])


@router.get("/plans", response_model=list[PlanSpec])
def list_plans() -> list[PlanSpec]:
    return [PLANS["free"], PLANS["pro"], PLANS["enterprise"]]
