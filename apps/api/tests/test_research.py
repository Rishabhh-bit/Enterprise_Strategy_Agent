import asyncio
import uuid
from datetime import UTC, datetime

from esa.agents.base import RunContext
from esa.agents.research import ResearchAgent, ResearchFinding


class _MockResearchProvider:
    name = "mock"

    async def search(self, query: str) -> list[ResearchFinding]:
        return [
            ResearchFinding(
                claim="Median B2B SaaS annual logo churn is 5.8%.",
                url="https://example.com/saas-benchmark-2026",
                retrieved_at=datetime.now(UTC).isoformat(),
                quote_under_15_words=(
                    "Median annual logo churn across B2B SaaS cohorts is 5.8 percent."
                ),
            )
        ]


def _ctx(emitted: list[tuple[str, dict[str, object]]]) -> RunContext:
    async def _emit(ev: str, data: dict[str, object]) -> None:
        emitted.append((ev, data))

    return RunContext(
        tenant_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        user_email="a@acme.test",
        user_role="Analyst",
        thread_id=uuid.uuid4(),
        run_id=uuid.uuid4(),
        emit=_emit,
    )


def test_research_agent_with_provider() -> None:
    emitted: list[tuple[str, dict[str, object]]] = []
    agent = ResearchAgent(provider=_MockResearchProvider())
    out = asyncio.run(agent.run(_ctx(emitted), {"question": "SaaS churn benchmark"}))

    findings: list[ResearchFinding] = out.data["findings"]
    assert len(findings) == 1
    assert findings[0].url == "https://example.com/saas-benchmark-2026"
    assert findings[0].retrieved_at
    assert findings[0].source_label == "external"
    assert len(findings[0].quote_under_15_words.split()) <= 15

    assert len(emitted) == 1
    assert emitted[0][0] == "evidence"
    assert emitted[0][1]["kind"] == "external"


def test_research_agent_unconfigured_continues_with_caveat() -> None:
    emitted: list[tuple[str, dict[str, object]]] = []
    agent = ResearchAgent()
    out = asyncio.run(agent.run(_ctx(emitted), {"question": "SaaS churn benchmark"}))
    assert out.data["findings"] == []
    assert out.data["citations"] == {}
    assert len(out.data["caveats"]) == 1
