import asyncio
from collections.abc import Awaitable, Callable

from esa.agents.base import AgentOutput
from esa.orchestrator.graphs import GraphNode


class DagCancelledError(Exception):
    """Raised when a run is cancelled between DAG waves."""


async def _run_node_with_retry(
    node: GraphNode,
    runner: Callable[[], Awaitable[AgentOutput]],
) -> AgentOutput:
    last_err: Exception | None = None
    for _ in range(node.retries + 1):
        try:
            return await asyncio.wait_for(runner(), timeout=node.timeout_s)
        except Exception as exc:
            last_err = exc
    raise RuntimeError(f"Node '{node.agent}' failed: {last_err}") from last_err


async def run_dag(
    nodes: list[GraphNode],
    runners: dict[str, Callable[[], Awaitable[AgentOutput]]],
    is_cancelled: Callable[[], bool] = lambda: False,
) -> dict[str, AgentOutput]:
    """Execute GraphNodes in topological waves; independent nodes run concurrently."""
    pending: dict[str, GraphNode] = {n.agent: n for n in nodes}
    completed: dict[str, AgentOutput] = {}

    while pending:
        if is_cancelled():
            raise DagCancelledError("Run cancelled")

        ready = [
            node
            for node in pending.values()
            if all(dep in completed or dep not in pending for dep in node.deps)
        ]
        if not ready:
            raise ValueError(f"Cycle detected in DAG: {list(pending.keys())}")

        tasks = [
            _run_node_with_retry(node, runners[node.agent])
            for node in ready
        ]
        results = await asyncio.gather(*tasks)
        for node, out in zip(ready, results, strict=True):
            completed[node.agent] = out
            del pending[node.agent]

    return completed
