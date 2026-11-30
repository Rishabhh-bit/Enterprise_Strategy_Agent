import asyncio
import time

from esa.agents.base import AgentOutput
from esa.orchestrator.dag import run_dag
from esa.orchestrator.graphs import build_graph


def test_dag_runs_search_and_research_concurrently() -> None:
    nodes = build_graph(
        {"data_analysis", "strategy_generation", "research_benchmarking", "search_retrieval"},
        has_documents=True,
    )
    order: list[str] = []

    async def make_runner(name: str, delay_s: float) -> AgentOutput:
        await asyncio.sleep(delay_s)
        order.append(name)
        return AgentOutput(data={"agent": name})

    t0 = time.perf_counter()
    outputs = asyncio.run(
        run_dag(
            nodes,
            {
                "search": lambda: make_runner("search", 0.25),
                "research": lambda: make_runner("research", 0.25),
                "analyst": lambda: make_runner("analyst", 0.05),
                "strategy": lambda: make_runner("strategy", 0.05),
            },
        )
    )
    elapsed = time.perf_counter() - t0

    assert set(outputs.keys()) == {"search", "research", "analyst", "strategy"}
    # Search and Research (0.25s each) ran concurrently, so total < 0.45s
    assert elapsed < 0.45, f"Expected concurrent execution (<0.45s), got {elapsed:.3f}s"
    assert order.index("strategy") > order.index("analyst")
    assert order.index("strategy") > order.index("research")
