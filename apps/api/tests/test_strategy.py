import asyncio
import uuid
from dataclasses import dataclass
from typing import Any

import pytest
from esa.agents.base import RunContext
from esa.agents.strategy import StrategyAgent, StrategyDraft
from pydantic import ValidationError


@dataclass
class _Res:
    scalars: dict[str, Any]


def test_strategy_draft_validation() -> None:
    # Recommendation must match one of the options
    with pytest.raises(ValidationError):
        StrategyDraft(
            answer_text="Test",
            decision="Choose",
            options=[
                {"name": "A", "effect": "e1", "cost": "c1", "time_to_impact": "t1"},
                {"name": "B", "effect": "e2", "cost": "c2", "time_to_impact": "t2"},
            ],
            recommendation="NonExistent",
            reasoning=["r"],
            risks=["risk"],
            flips_if=["flip"],
            next_30_days=["step"],
        )

    # Empty risks rejected
    with pytest.raises(ValidationError):
        StrategyDraft(
            answer_text="Test",
            decision="Choose",
            options=[
                {"name": "A", "effect": "e1", "cost": "c1", "time_to_impact": "t1"},
                {"name": "B", "effect": "e2", "cost": "c2", "time_to_impact": "t2"},
            ],
            recommendation="A",
            reasoning=["r"],
            risks=[],
            flips_if=["flip"],
            next_30_days=["step"],
        )


def test_strategy_agent_grounds_numerals_and_cites() -> None:
    agent = StrategyAgent()
    ctx = RunContext(
        tenant_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        user_email="a@acme.test",
        user_role="Analyst",
        thread_id=uuid.uuid4(),
        run_id=uuid.uuid4(),
    )
    out = asyncio.run(
        agent.run(
            ctx,
            {
                "question": "What should we do about Q3 churn?",
                "results": {"m1": _Res(scalars={"overall_churn_pct": 5.0})},
                "allowed_cites": ["c1"],
            },
        )
    )
    answer = out.data["answer"]
    brief = out.data["brief"]
    assert "5.0" in answer.text
    assert answer.cites == ["c1"]
    assert brief.recommendation in {o.name for o in brief.options}
    assert len(brief.options) >= 2
    assert len(brief.risks) >= 1
    assert len(brief.flips_if) >= 1
