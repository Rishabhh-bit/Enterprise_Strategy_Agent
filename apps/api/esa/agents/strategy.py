import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, model_validator

from esa.agents.base import AgentOutput, RunContext
from esa.blocks import AnswerBlock, BriefBlock, BriefOption
from esa.config import get_settings
from esa.grounding import HasScalars, ground, ground_with_retry
from esa.llm import LLMClient, get_llm_client

PROMPT_PATH = Path(__file__).resolve().parent.parent / "prompts" / "strategy_v1.md"


class StrategyDraft(BaseModel):
    answer_text: str
    cites: list[str] = []
    decision: str
    options: list[BriefOption] = Field(min_length=2, max_length=4)
    recommendation: str
    reasoning: list[str] = Field(min_length=1)
    risks: list[str] = Field(min_length=1)
    flips_if: list[str] = Field(min_length=1)
    next_30_days: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def _validate_recommendation_matches_option(self) -> "StrategyDraft":
        option_names = {o.name for o in self.options}
        if self.recommendation not in option_names:
            raise ValueError(
                f"recommendation '{self.recommendation}' must match one of "
                f"{sorted(option_names)}"
            )
        return self


class StrategyAgent:
    name = "strategy"

    def __init__(self, llm: LLMClient | None = None) -> None:
        self._llm = llm or get_llm_client()

    async def run(self, ctx: RunContext, inputs: dict[str, Any]) -> AgentOutput:
        settings = get_settings()
        question = str(inputs.get("question", ""))
        results: Mapping[str, HasScalars] = inputs.get("results", {})
        passages = inputs.get("passages", [])
        findings = inputs.get("findings", [])
        allowed_cites: set[str] = set(inputs.get("allowed_cites", []))

        placeholders = [
            f"{rid}.{field}" for rid, res in results.items() for field in res.scalars
        ]
        prompt = (
            f"QUESTION: {question}\n"
            f"PLACEHOLDERS: {json.dumps(placeholders)}\n"
            f"ALLOWED_CITES: {json.dumps(sorted(allowed_cites))}\n"
            f"PASSAGES_COUNT: {len(passages)}\n"
            f"FINDINGS_COUNT: {len(findings)}"
        )
        system_prompt = PROMPT_PATH.read_text(encoding="utf-8")

        draft, tin, tout = await self._llm.complete_json(
            model=settings.esa_model_strategy,
            system_prompt=system_prompt,
            user_prompt=prompt,
            schema=StrategyDraft,
        )

        # Validate citations only reference given IDs
        filtered_cites = [c for c in draft.cites if not allowed_cites or c in allowed_cites]

        # Ground all narrative text (answer + brief lists)
        async def _reprompt(err: str) -> str:
            retry_draft, _, _ = await self._llm.complete_json(
                model=settings.esa_model_strategy,
                system_prompt=system_prompt,
                user_prompt=f"ERROR: {err}\n{prompt}",
                schema=StrategyDraft,
            )
            return retry_draft.answer_text

        grounded_answer, _, fallback_caveat = await ground_with_retry(
            draft.answer_text,
            results,
            _reprompt,
        )

        def _ground_list(items: list[str]) -> list[str]:
            out: list[str] = []
            for item in items:
                out.append(ground(item, results))
            return out

        brief = BriefBlock(
            type="brief",
            decision=ground(draft.decision, results),
            options=draft.options,
            recommendation=draft.recommendation,
            reasoning=_ground_list(draft.reasoning),
            risks=_ground_list(draft.risks),
            flips_if=_ground_list(draft.flips_if),
            next_30_days=_ground_list(draft.next_30_days),
        )
        answer = AnswerBlock(
            type="answer",
            text=grounded_answer if grounded_answer is not None else "See decision brief below.",
            cites=filtered_cites if grounded_answer is not None else [],
        )

        caveats: list[str] = []
        if fallback_caveat:
            caveats.append(fallback_caveat)

        return AgentOutput(
            data={
                "answer": answer,
                "brief": brief,
                "caveats": caveats,
            },
            tokens_in=tin,
            tokens_out=tout,
            prompt_version="strategy_v1",
        )
