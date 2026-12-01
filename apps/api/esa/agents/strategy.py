import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, model_validator

from esa.agents.base import AgentOutput, RunContext
from esa.blocks import AnswerBlock, BriefBlock, BriefOption
from esa.config import get_settings
from esa.grounding import (
    GroundingError,
    HasScalars,
    build_fallback_figures,
    ground,
    ground_brief_options,
)
from esa.llm import LLMClient, get_llm_client, model_for_role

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
        workspace_context = str(inputs.get("workspace_context", "") or "")[:500]

        placeholders = [
            f"{rid}.{field}" for rid, res in results.items() for field in res.scalars
        ]
        prompt = (
            f"QUESTION: {question}\n"
            f"WORKSPACE_CONTEXT: {workspace_context}\n"
            f"PLACEHOLDERS: {json.dumps(placeholders)}\n"
            f"ALLOWED_CITES: {json.dumps(sorted(allowed_cites))}\n"
            f"PASSAGES_COUNT: {len(passages)}\n"
            f"FINDINGS_COUNT: {len(findings)}"
        )
        system_prompt = PROMPT_PATH.read_text(encoding="utf-8")

        model = settings.esa_model_strategy or model_for_role("strategy")
        draft, tin, tout = await self._llm.complete_json(
            model=model,
            system_prompt=system_prompt,
            user_prompt=prompt,
            schema=StrategyDraft,
        )

        def _ground_draft(d: StrategyDraft) -> tuple[AnswerBlock, BriefBlock]:
            cites = [c for c in d.cites if not allowed_cites or c in allowed_cites]
            ans_text = ground(d.answer_text, results)
            opts = ground_brief_options(d.options, results)
            brief_obj = BriefBlock(
                type="brief",
                decision=ground(d.decision, results),
                options=opts,
                recommendation=ground(d.recommendation, results),
                reasoning=[ground(x, results) for x in d.reasoning],
                risks=[ground(x, results) for x in d.risks],
                flips_if=[ground(x, results) for x in d.flips_if],
                next_30_days=[ground(x, results) for x in d.next_30_days],
            )
            return AnswerBlock(type="answer", text=ans_text, cites=cites), brief_obj

        caveats: list[str] = []
        brief: BriefBlock | None = None
        fallback_figs = None
        try:
            answer, brief = _ground_draft(draft)
        except GroundingError as err1:
            retry_draft, r_in, r_out = await self._llm.complete_json(
                model=model,
                system_prompt=system_prompt,
                user_prompt=f"ERROR: {err1}\n{prompt}",
                schema=StrategyDraft,
            )
            tin += r_in
            tout += r_out
            try:
                answer, brief = _ground_draft(retry_draft)
            except GroundingError:
                answer = AnswerBlock(
                    type="answer",
                    text="See computed figures below.",
                    cites=[],
                )
                fallback_figs = build_fallback_figures(results)
                caveats.append("Narrative withheld: could not ground all figures.")

        return AgentOutput(
            data={
                "answer": answer,
                "brief": brief,
                "figures": fallback_figs,
                "caveats": caveats,
            },
            tokens_in=tin,
            tokens_out=tout,
            prompt_version="strategy_v1",
        )
