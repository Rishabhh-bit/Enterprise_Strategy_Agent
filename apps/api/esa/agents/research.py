import asyncio
from datetime import UTC, datetime
from typing import Any, Protocol
from urllib.parse import quote_plus
from urllib.robotparser import RobotFileParser

import httpx
from pydantic import BaseModel, field_validator

from esa.agents.base import AgentOutput, RunContext
from esa.blocks import Citation


class ResearchFinding(BaseModel):
    claim: str
    url: str
    retrieved_at: str
    quote_under_15_words: str
    source_label: str = "external"

    @field_validator("quote_under_15_words")
    @classmethod
    def _check_quote_length(cls, v: str) -> str:
        words = v.split()
        if len(words) > 15:
            return " ".join(words[:15])
        return v


class ResearchProvider(Protocol):
    name: str

    async def search(self, query: str) -> list[ResearchFinding]: ...


class UnconfiguredResearchProvider:
    name = "unconfigured"

    async def search(self, query: str) -> list[ResearchFinding]:
        return []


class SecEdgarProvider:
    """SEC EDGAR full-text search provider respecting robots.txt and rate limits."""

    name = "sec_edgar"
    _BASE_URL = "https://efts.sec.gov/LATEST/search-index"
    _USER_AGENT = "ESA-EnterpriseStrategyAgent/0.1 (research@esa.local)"
    _RATE_LIMIT_S = 0.2

    def __init__(self) -> None:
        self._last_call = 0.0

    async def _allowed_by_robots(self, client: httpx.AsyncClient) -> bool:
        try:
            resp = await client.get(
                "https://www.sec.gov/robots.txt",
                headers={"User-Agent": self._USER_AGENT},
                timeout=5.0,
            )
            if resp.status_code != 200:
                return True
            rp = RobotFileParser()
            rp.parse(resp.text.splitlines())
            return rp.can_fetch(self._USER_AGENT, self._BASE_URL)
        except Exception:
            return True

    async def search(self, query: str) -> list[ResearchFinding]:
        now_loop = asyncio.get_running_loop().time()
        wait = self._RATE_LIMIT_S - (now_loop - self._last_call)
        if wait > 0:
            await asyncio.sleep(wait)
        self._last_call = asyncio.get_running_loop().time()

        async with httpx.AsyncClient(timeout=10.0) as client:
            if not await self._allowed_by_robots(client):
                return []
            resp = await client.get(
                f"{self._BASE_URL}?q={quote_plus(query)}",
                headers={"User-Agent": self._USER_AGENT},
            )
            if resp.status_code != 200:
                return []
            data = resp.json()
            hits = data.get("hits", {}).get("hits", [])[:5]
            retrieved_at = datetime.now(UTC).isoformat()
            findings: list[ResearchFinding] = []
            for h in hits:
                src = h.get("_source", {})
                entity = str(src.get("display_names", ["SEC Filing"])[0])
                form = str(src.get("form", "10-K"))
                adsh = str(h.get("_id", "")).split(":")[0].replace("-", "")
                url = f"https://www.sec.gov/Archives/edgar/data/{adsh}" if adsh else "https://www.sec.gov/edgar/searchedgar/companysearch"
                findings.append(
                    ResearchFinding(
                        claim=f"{entity} {form} filing references {query[:60]}",
                        url=url,
                        retrieved_at=retrieved_at,
                        quote_under_15_words=f"{entity} {form} filing",
                    )
                )
            return findings


class ResearchAgent:
    name = "research"

    def __init__(self, provider: ResearchProvider | None = None) -> None:
        self._provider: ResearchProvider = provider or UnconfiguredResearchProvider()

    async def run(self, ctx: RunContext, inputs: dict[str, Any]) -> AgentOutput:
        query = str(inputs.get("question", ""))
        findings = await self._provider.search(query)

        if not findings:
            return AgentOutput(
                data={
                    "findings": [],
                    "citations": {},
                    "caveats": [
                        "External research provider not configured or returned no findings; "
                        "external benchmarks omitted."
                    ],
                },
                prompt_version="research_v1",
            )

        citations: dict[str, Citation] = {}
        for idx, f in enumerate(findings, start=1):
            cid = f"r{idx}"
            cit = Citation(
                id=cid,
                kind="external",
                url=f.url,
                retrieved_at=f.retrieved_at,
            )
            citations[cid] = cit
            if ctx.emit is not None:
                await ctx.emit("evidence", cit.model_dump())

        return AgentOutput(
            data={
                "findings": findings,
                "citations": citations,
                "caveats": [
                    f"External research ({len(findings)} finding(s)) is labeled external "
                    "and kept separate from internal metrics."
                ],
            },
            prompt_version="research_v1",
        )
