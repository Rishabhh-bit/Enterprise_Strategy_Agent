from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field


class Citation(BaseModel):
    id: str
    kind: Literal["query", "passage", "external"]
    result_id: str | None = None
    sql: str | None = None
    row_count: int | None = None
    file_id: str | None = None
    page: int | None = None
    span: tuple[int, int] | None = None
    url: str | None = None
    retrieved_at: str | None = None


class AnswerBlock(BaseModel):
    type: Literal["answer"] = "answer"
    text: str
    cites: list[str] = []


class FigureItem(BaseModel):
    label: str
    value: str
    delta: str | None = None
    unit: str | None = None


class FiguresBlock(BaseModel):
    type: Literal["figures"] = "figures"
    items: list[FigureItem] = Field(min_length=2, max_length=4)


class ExhibitBlock(BaseModel):
    type: Literal["exhibit"] = "exhibit"
    kind: Literal[
        "line", "bar", "pie", "scatter", "heatmap", "funnel", "waterfall", "table"
    ]
    result_id: str
    encoding: dict[str, Any]
    caption: str


class BriefOption(BaseModel):
    name: str
    effect: str
    cost: str
    time_to_impact: str
    cites: list[str] = []
    assumption: bool = False
    basis: str | None = None


class BriefBlock(BaseModel):
    type: Literal["brief"] = "brief"
    decision: str
    options: list[BriefOption] = Field(min_length=2, max_length=4)
    recommendation: str
    reasoning: list[str]
    risks: list[str]
    flips_if: list[str]
    next_30_days: list[str]


class CaveatsBlock(BaseModel):
    type: Literal["caveats"] = "caveats"
    items: list[str]


class TraceStep(BaseModel):
    agent: Literal["router", "search", "analyst", "research", "strategy"]
    ms: int
    detail: str


class TraceBlock(BaseModel):
    type: Literal["trace"] = "trace"
    steps: list[TraceStep]
    total_ms: int
    cost_usd: float


Block = Annotated[
    AnswerBlock | FiguresBlock | ExhibitBlock | BriefBlock | CaveatsBlock | TraceBlock,
    Field(discriminator="type"),
]


class Message(BaseModel):
    id: str
    thread_id: str
    role: Literal["user", "assistant"]
    blocks: list[Block]
    citations: dict[str, Citation] = {}


def validate_block_order(blocks: list[Block]) -> None:
    """Enforce assistant block order: answer, figures?, exhibit*, brief?, caveats, trace."""
    types = [b.type for b in blocks]
    idx = 0
    n = len(types)

    if idx >= n or types[idx] != "answer":
        raise ValueError(f"Expected 'answer' first, got {types}")
    idx += 1

    if idx < n and types[idx] == "figures":
        idx += 1

    while idx < n and types[idx] == "exhibit":
        idx += 1

    if idx < n and types[idx] == "brief":
        idx += 1

    if idx >= n or types[idx] != "caveats":
        raise ValueError(f"Expected 'caveats' after exhibits/brief, got {types}")
    idx += 1

    if idx >= n or types[idx] != "trace":
        raise ValueError(f"Expected 'trace' last, got {types}")
    idx += 1

    if idx != n:
        raise ValueError(f"Unexpected trailing blocks in {types}")
