import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol


@dataclass
class RunContext:
    tenant_id: uuid.UUID
    user_id: uuid.UUID
    user_email: str
    user_role: str
    thread_id: uuid.UUID
    run_id: uuid.UUID
    scope: dict[str, Any] = field(default_factory=dict)
    emit: Callable[[str, dict[str, Any]], Awaitable[None]] | None = None
    cancelled: Callable[[], bool] = lambda: False
    local_tables: dict[str, Path] | None = None


@dataclass
class AgentOutput:
    data: dict[str, Any] = field(default_factory=dict)
    tokens_in: int = 0
    tokens_out: int = 0
    prompt_version: str = "v1"


class Agent(Protocol):
    name: str

    async def run(self, ctx: RunContext, inputs: dict[str, Any]) -> AgentOutput: ...
