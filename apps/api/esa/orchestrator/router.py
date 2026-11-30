from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from esa.config import get_settings
from esa.llm import LLMClient, get_llm_client

PROMPT_PATH = Path(__file__).resolve().parent.parent / "prompts" / "router_v1.md"

IntentType = Literal[
    "data_analysis",
    "search_retrieval",
    "strategy_generation",
    "research_benchmarking",
    "visualization_request",
    "multi_modal_query",
]


class IntentItem(BaseModel):
    type: IntentType
    confidence: float


class RouterScope(BaseModel):
    file_ids: list[str] = []
    time_range: str | None = None


class RouterDecision(BaseModel):
    intents: list[IntentItem] = []
    needs_clarification: bool = False
    clarifying_question: str | None = None
    scope: RouterScope = RouterScope()


async def route_question(
    question: str,
    llm: LLMClient | None = None,
    history: str = "",
) -> tuple[RouterDecision, int, int]:
    client = llm or get_llm_client()
    settings = get_settings()
    system_prompt = PROMPT_PATH.read_text(encoding="utf-8")
    prompt = f"HISTORY:\n{history}\n\nQUESTION: {question}" if history else question

    decision, tin, tout = await client.complete_json(
        model=settings.esa_model_router,
        system_prompt=system_prompt,
        user_prompt=prompt,
        schema=RouterDecision,
    )

    kept = [i for i in decision.intents if i.confidence >= 0.7]
    if not kept:
        return (
            RouterDecision(
                intents=[],
                needs_clarification=True,
                clarifying_question=decision.clarifying_question
                or "Which dataset or metric would you like me to analyze?",
                scope=decision.scope,
            ),
            tin,
            tout,
        )

    return (
        RouterDecision(
            intents=kept,
            needs_clarification=False,
            clarifying_question=None,
            scope=decision.scope,
        ),
        tin,
        tout,
    )
