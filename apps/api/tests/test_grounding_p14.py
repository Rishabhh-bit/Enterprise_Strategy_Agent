from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass
from typing import Any, TypeVar

from esa.agents.base import RunContext
from esa.agents.strategy import StrategyAgent, StrategyDraft
from esa.grounding import audit_rendered_text_numbers, format_scalar, ground
from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


@dataclass
class _StubResult:
    scalars: dict[str, Any]


class _InventedNumbersLLM:
    def __init__(self, *, fix_on_retry: bool) -> None:
        self.calls = 0
        self.fix_on_retry = fix_on_retry

    async def complete_json(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        schema: type[T],
    ) -> tuple[T, int, int]:
        self.calls += 1
        assert schema is StrategyDraft
        if self.calls == 1 or not self.fix_on_retry:
            # Invented numbers in option without assumption=True
            return (
                schema.model_validate(
                    {
                        "answer_text": "Churn is {{m1.churn_pct|pct1}} [c1].",
                        "cites": ["c1"],
                        "decision": "Select retention plan.",
                        "options": [
                            {
                                "name": "Option A",
                                "effect": "Reduces churn by 2.5%",
                                "cost": "$50,000",
                                "time_to_impact": "30 days",
                                "assumption": False,
                            },
                            {
                                "name": "Option B",
                                "effect": "Reduces churn by 1.2%",
                                "cost": "$20,000",
                                "time_to_impact": "60 days",
                                "assumption": False,
                            },
                        ],
                        "recommendation": "Option A",
                        "reasoning": ["Based on {{m1.churn_pct|pct1}}."],
                        "risks": ["Execution risk."],
                        "flips_if": ["Churn drops below threshold."],
                        "next_30_days": ["Launch pilot."],
                    }
                ),
                20,
                20,
            )
        return (
            schema.model_validate(
                {
                    "answer_text": "Churn is {{m1.churn_pct|pct1}} [c1].",
                    "cites": ["c1"],
                    "decision": "Select retention plan.",
                    "options": [
                        {
                            "name": "Option A",
                            "effect": "Reduces churn",
                            "cost": "$50,000",
                            "time_to_impact": "30 days",
                            "assumption": True,
                            "basis": "Historical CSM benchmark",
                        },
                        {
                            "name": "Option B",
                            "effect": "Targeted discount",
                            "cost": "$20,000",
                            "time_to_impact": "60 days",
                            "assumption": True,
                            "basis": "Prior discount model",
                        },
                    ],
                    "recommendation": "Option A",
                    "reasoning": ["Based on {{m1.churn_pct|pct1}}."],
                    "risks": ["Execution risk."],
                    "flips_if": ["Churn drops below threshold."],
                    "next_30_days": ["Launch pilot."],
                }
            ),
            20,
            20,
        )


def _ctx() -> RunContext:
    return RunContext(
        tenant_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        user_email="owner@acme.test",
        user_role="Owner",
        thread_id=uuid.uuid4(),
        run_id=uuid.uuid4(),
    )


def test_invented_numbers_in_brief_options_rejected_and_retried() -> None:
    results = {"m1": _StubResult(scalars={"churn_pct": 7.5, "total_mrr": 12000})}
    llm = _InventedNumbersLLM(fix_on_retry=True)
    out = asyncio.run(
        StrategyAgent(llm=llm).run(
            _ctx(),
            {"question": "What should we do?", "results": results, "allowed_cites": ["c1"]},
        )
    )
    assert llm.calls == 2
    assert out.data["brief"] is not None
    assert out.data["brief"].options[0].assumption is True


def test_persistent_invented_numbers_falls_back_to_figures_with_caveat() -> None:
    results = {"m1": _StubResult(scalars={"churn_pct": 7.5, "total_mrr": 12000})}
    llm = _InventedNumbersLLM(fix_on_retry=False)
    out = asyncio.run(
        StrategyAgent(llm=llm).run(
            _ctx(),
            {"question": "What should we do?", "results": results, "allowed_cites": ["c1"]},
        )
    )
    assert llm.calls == 2
    assert out.data["brief"] is None
    assert out.data["figures"] is not None
    assert "Narrative withheld: could not ground all figures." in out.data["caveats"]


def test_200_run_number_audit_zero_violations() -> None:
    violations = 0
    for i in range(200):
        val = round(10.0 + i * 0.37, 2)
        cnt = 100 + i
        res = {"m1": _StubResult(scalars={"churn_pct": val, "accounts": cnt})}
        rendered = ground(
            "In Q3 2026, churn was {{m1.churn_pct|pct1}} across {{m1.accounts|int}} accounts [c1].",
            res,
        )
        allowed = {
            format_scalar(val, "pct1"),
            format_scalar(cnt, "int"),
            str(val),
            str(cnt),
        }
        bad = audit_rendered_text_numbers(rendered, allowed)
        violations += len(bad)
    assert violations == 0
