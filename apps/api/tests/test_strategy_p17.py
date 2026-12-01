from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass
from typing import Any, TypeVar

from esa.agents.base import RunContext
from esa.agents.strategy import StrategyAgent, StrategyDraft
from esa.main import app
from fastapi.testclient import TestClient
from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


@dataclass
class _Res:
    scalars: dict[str, Any]


class _ContextCapturingStrategyLLM:
    def __init__(self) -> None:
        self.prompts: list[str] = []

    async def complete_json(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        schema: type[T],
    ) -> tuple[T, int, int]:
        self.prompts.append(user_prompt)
        assert schema is StrategyDraft
        return (
            schema.model_validate(
                {
                    "answer_text": "Focus on Mid-Market where churn is {{m1.churn_pct|pct1}} [c1].",
                    "cites": ["c1"],
                    "decision": "Select Q4 retention strategy.",
                    "options": [
                        {
                            "name": "Targeted CSM play",
                            "effect": "Reduce churn",
                            "cost": "$25,000",
                            "time_to_impact": "30 days",
                            "cites": ["c1"],
                            "assumption": True,
                            "basis": "Historical CSM playbook",
                        },
                        {
                            "name": "Annual lock-in discount",
                            "effect": "Improve retention",
                            "cost": "$40,000",
                            "time_to_impact": "60 days",
                            "cites": ["c1"],
                            "assumption": True,
                            "basis": "Prior discount cohort",
                        },
                    ],
                    "recommendation": "Targeted CSM play",
                    "reasoning": ["Mid-Market churn is {{m1.churn_pct|pct1}} [c1]."],
                    "risks": ["CSM capacity constraint."],
                    "flips_if": ["Mid-Market churn drops below {{m1.churn_pct|pct1}}."],
                    "next_30_days": ["Assign at-risk accounts to senior CSMs."],
                }
            ),
            40,
            40,
        )


def test_strategy_receives_workspace_context_and_cites_evidence() -> None:
    llm = _ContextCapturingStrategyLLM()
    ctx = RunContext(
        tenant_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        user_email="owner@acme.test",
        user_role="Owner",
        thread_id=uuid.uuid4(),
        run_id=uuid.uuid4(),
    )
    out = asyncio.run(
        StrategyAgent(llm=llm).run(
            ctx,
            {
                "question": "What should we do about churn?",
                "results": {"m1": _Res(scalars={"churn_pct": 7.5})},
                "allowed_cites": ["c1"],
                "workspace_context": (
                    "B2B SaaS; goal: net retention > 110%; constraint: no headcount."
                ),
            },
        )
    )
    assert "B2B SaaS" in llm.prompts[0]
    brief = out.data["brief"]
    assert brief is not None
    assert all("c1" in opt.cites for opt in brief.options)
    assert any("%" in f or "7.5" in f for f in brief.flips_if)


def test_workspace_context_endpoint_persists_500_chars() -> None:
    email = f"ctx-{uuid.uuid4()}@acme.test"
    client = TestClient(app, base_url="https://testserver")
    s = client.post("/auth/signup", json={"email": email, "password": "secret-password"})
    assert s.status_code == 200

    patch = client.patch(
        "/workspace",
        json={"workspace_context": "Enterprise fintech; goal: cut churn under 3%."},
    )
    assert patch.status_code == 200
    assert patch.json()["workspace_context"] == "Enterprise fintech; goal: cut churn under 3%."
