import json
import re
from typing import Any, Protocol, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from esa.config import get_settings

T = TypeVar("T", bound=BaseModel)


class LLMClient(Protocol):
    async def complete_json(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        schema: type[T],
    ) -> tuple[T, int, int]:
        """Return (parsed_model, tokens_in, tokens_out)."""
        ...


class OpenAICompatibleLLMClient:
    """HTTP JSON-mode client for OpenAI-compatible endpoints."""

    def __init__(self, api_key: str, base_url: str = "https://api.openai.com/v1") -> None:
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")

    async def complete_json(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        schema: type[T],
    ) -> tuple[T, int, int]:
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        last_err: Exception | None = None
        async with httpx.AsyncClient(timeout=45.0) as client:
            for attempt in range(2):
                resp = await client.post(
                    f"{self._base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {self._api_key}"},
                    json={
                        "model": model or "gpt-4o-mini",
                        "messages": messages,
                        "response_format": {"type": "json_object"},
                        "temperature": 0,
                    },
                )
                resp.raise_for_status()
                body = resp.json()
                raw = body["choices"][0]["message"]["content"]
                usage = body.get("usage", {})
                tin = int(usage.get("prompt_tokens", 0))
                tout = int(usage.get("completion_tokens", 0))
                try:
                    return schema.model_validate_json(raw), tin, tout
                except ValidationError as exc:
                    last_err = exc
                    if attempt == 0:
                        messages.append({"role": "assistant", "content": raw})
                        messages.append(
                            {
                                "role": "user",
                                "content": f"Validation error: {exc}. Return valid JSON only.",
                            }
                        )
        raise ValueError(f"LLM JSON validation failed: {last_err}")


class StubLLMClient:
    """Deterministic local client used when ESA_LLM_PROVIDER=stub."""

    async def complete_json(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        schema: type[T],
    ) -> tuple[T, int, int]:
        name = schema.__name__
        payload = self._dispatch(name, user_prompt)
        return schema.model_validate(payload), len(user_prompt) // 4, 64

    def _dispatch(self, schema_name: str, user_prompt: str) -> dict[str, Any]:
        if schema_name == "RouterDecision":
            return self._route(user_prompt)
        if schema_name == "AnalystPlan":
            return self._analyst_plan(user_prompt)
        if schema_name == "ExhibitChoice":
            return self._exhibit_choice(user_prompt)
        if schema_name == "GroundedNarrative":
            return self._narrative(user_prompt)
        if schema_name == "StrategyDraft":
            return self._strategy_draft(user_prompt)
        return {}

    def _route(self, prompt: str) -> dict[str, Any]:
        q = prompt.lower()
        intents: list[dict[str, Any]] = []
        if any(k in q for k in ("chart", "plot", "graph", "trend", "visual")):
            intents.append({"type": "visualization_request", "confidence": 0.92})
        if any(k in q for k in ("policy", "document", "contract", "pdf", "note")):
            intents.append({"type": "search_retrieval", "confidence": 0.88})
        if any(k in q for k in ("recommend", "strategy", "should we", "decision", "option")):
            intents.append({"type": "strategy_generation", "confidence": 0.9})
        if any(k in q for k in ("competitor", "market", "benchmark", "industry")):
            intents.append({"type": "research_benchmarking", "confidence": 0.85})
        if not intents or any(
            k in q
            for k in (
                "churn",
                "mrr",
                "arr",
                "revenue",
                "count",
                "how many",
                "average",
                "avg",
                "sum",
                "total",
                "top",
                "rate",
                "segment",
                "plan",
                "usage",
                "accounts",
            )
        ):
            intents.append({"type": "data_analysis", "confidence": 0.95})
        return {
            "intents": intents,
            "needs_clarification": False,
            "clarifying_question": None,
            "scope": {"file_ids": [], "time_range": None},
        }

    def _analyst_plan(self, prompt: str) -> dict[str, Any]:
        # Extract table names from prompt
        tables = re.findall(r"TABLE\s+([a-zA-Z0-9_]+)", prompt)
        q_match = re.search(r"QUESTION:\s*(.+)", prompt)
        q = (q_match.group(1) if q_match else prompt).strip()
        ql = q.lower()
        hist_match = re.search(r"HISTORY:\s*(.*?)\nQUESTION:", prompt, re.DOTALL)
        hist = (hist_match.group(1) if hist_match else "").lower()

        # Golden-eval & SaaS demo SQL patterns against real DuckDB tables
        if "sales_saas" in tables or "accounts" in tables:
            sql, scalars = self._saas_sql(ql, tables, hist)
            return {
                "steps": [
                    {
                        "id": "m1",
                        "purpose": q,
                        "sql": sql,
                        "scalars": scalars,
                    }
                ]
            }

        # Generic fallback on first available table
        tbl = tables[0] if tables else "data"
        return {
            "steps": [
                {
                    "id": "m1",
                    "purpose": q,
                    "sql": f"SELECT COUNT(*) AS row_count FROM {tbl}",
                    "scalars": [{"name": "row_count", "expr": "MAX(row_count)"}],
                }
            ]
        }

    def _saas_sql(
        self, ql: str, tables: list[str], hist: str = ""
    ) -> tuple[str, list[dict[str, str]]]:
        if "mid-market" in ql and ("drill" in ql or "churn" in hist):
            return (
                "SELECT a.segment, ROUND(100.0 * COUNT(DISTINCT c.account_id) / "
                "COUNT(DISTINCT a.account_id), 2) AS churn_pct, "
                "COUNT(DISTINCT c.account_id) AS churned_accounts "
                "FROM accounts a LEFT JOIN churn_events c "
                "ON a.account_id = c.account_id AND c.quarter = 'Q3 2026' "
                "WHERE a.segment = 'Mid-Market' GROUP BY a.segment",
                [
                    {"name": "mid_market_churn_pct", "expr": "MAX(churn_pct)"},
                    {"name": "mid_market_churned", "expr": "MAX(churned_accounts)"},
                ],
            )
        if "churn" in ql and "q3" in ql and "segment" in ql:
            return (
                "SELECT a.segment, ROUND(100.0 * COUNT(DISTINCT c.account_id) / "
                "COUNT(DISTINCT a.account_id), 2) AS churn_pct "
                "FROM accounts a LEFT JOIN churn_events c "
                "ON a.account_id = c.account_id AND c.quarter = 'Q3 2026' "
                "GROUP BY a.segment ORDER BY churn_pct DESC",
                [{"name": "top_churn_pct", "expr": "MAX(churn_pct)"}],
            )
        if "churn" in ql and "q3" in ql:
            return (
                "SELECT ROUND(100.0 * COUNT(DISTINCT c.account_id) / "
                "(SELECT COUNT(*) FROM accounts), 2) AS overall_churn_pct, "
                "COUNT(DISTINCT c.account_id) AS churned_accounts "
                "FROM churn_events c WHERE c.quarter = 'Q3 2026'",
                [
                    {"name": "overall_churn_pct", "expr": "MAX(overall_churn_pct)"},
                    {"name": "churned_accounts", "expr": "MAX(churned_accounts)"},
                ],
            )
        if "churn" in ql and "month" in ql:
            return (
                "SELECT month, COUNT(*) AS churned_count FROM churn_events "
                "GROUP BY month ORDER BY month",
                [{"name": "total_churned", "expr": "SUM(churned_count)"}],
            )
        if "total" in ql and "mrr" in ql and "segment" in ql:
            return (
                "SELECT segment, SUM(mrr) AS total_mrr FROM accounts "
                "GROUP BY segment ORDER BY total_mrr DESC",
                [{"name": "total_mrr", "expr": "SUM(total_mrr)"}],
            )
        if ("total" in ql or "sum" in ql) and "mrr" in ql:
            return (
                "SELECT SUM(mrr) AS total_mrr, COUNT(*) AS account_count FROM accounts",
                [
                    {"name": "total_mrr", "expr": "MAX(total_mrr)"},
                    {"name": "account_count", "expr": "MAX(account_count)"},
                ],
            )
        if "arr" in ql and "segment" in ql:
            return (
                "SELECT segment, SUM(mrr) * 12 AS total_arr FROM accounts "
                "GROUP BY segment ORDER BY total_arr DESC",
                [{"name": "total_arr", "expr": "SUM(total_arr)"}],
            )
        if "arr" in ql:
            return (
                "SELECT SUM(mrr) * 12 AS total_arr FROM accounts",
                [{"name": "total_arr", "expr": "MAX(total_arr)"}],
            )
        if ("average" in ql or "avg" in ql) and "mrr" in ql and "plan" in ql:
            return (
                "SELECT plan, ROUND(AVG(mrr), 2) AS avg_mrr FROM accounts "
                "GROUP BY plan ORDER BY avg_mrr DESC",
                [{"name": "max_avg_mrr", "expr": "MAX(avg_mrr)"}],
            )
        if ("average" in ql or "avg" in ql) and "mrr" in ql:
            return (
                "SELECT ROUND(AVG(mrr), 2) AS avg_mrr FROM accounts",
                [{"name": "avg_mrr", "expr": "MAX(avg_mrr)"}],
            )
        if "how many accounts" in ql or "total accounts" in ql or "account count" in ql:
            if "segment" in ql:
                return (
                    "SELECT segment, COUNT(*) AS account_count FROM accounts "
                    "GROUP BY segment ORDER BY account_count DESC",
                    [{"name": "total_accounts", "expr": "SUM(account_count)"}],
                )
            if "plan" in ql:
                return (
                    "SELECT plan, COUNT(*) AS account_count FROM accounts "
                    "GROUP BY plan ORDER BY account_count DESC",
                    [{"name": "total_accounts", "expr": "SUM(account_count)"}],
                )
            return (
                "SELECT COUNT(*) AS account_count FROM accounts",
                [{"name": "account_count", "expr": "MAX(account_count)"}],
            )
        if "active seats" in ql or "usage" in ql:
            return (
                "SELECT month, ROUND(AVG(active_seats), 2) AS avg_active_seats "
                "FROM monthly_usage GROUP BY month ORDER BY month",
                [{"name": "avg_active_seats", "expr": "AVG(avg_active_seats)"}],
            )
        if "pricing" in ql or "price" in ql:
            return (
                "SELECT plan, monthly_price, included_seats FROM pricing ORDER BY monthly_price",
                [{"name": "max_price", "expr": "MAX(monthly_price)"}],
            )
        tbl = tables[0]
        return (
            f"SELECT COUNT(*) AS row_count FROM {tbl}",
            [{"name": "row_count", "expr": "MAX(row_count)"}],
        )

    def _exhibit_choice(self, prompt: str) -> dict[str, Any]:
        # Parse columns from prompt
        cols_match = re.search(r"COLUMNS:\s*(\[.*?\])", prompt)
        cols: list[str] = json.loads(cols_match.group(1)) if cols_match else ["x", "y"]
        if len(cols) >= 2:
            kind = "line" if cols[0] in ("month", "date", "quarter") else "bar"
            return {
                "kind": kind,
                "encoding": {"x": cols[0], "y": cols[1]},
                "caption": f"Exhibit 1. {cols[1]} by {cols[0]}.",
            }
        return {
            "kind": "table",
            "encoding": {"x": cols[0] if cols else "value"},
            "caption": "Exhibit 1. Query result.",
        }

    def _narrative(self, prompt: str) -> dict[str, Any]:
        # Build a grounded template using the first available scalar placeholder
        ph_match = re.search(r"PLACEHOLDERS:\s*(\[.*?\])", prompt)
        placeholders: list[str] = json.loads(ph_match.group(1)) if ph_match else []
        if placeholders:
            first = placeholders[0]
            return {
                "text": f"The computed result is {{{{{first}}}}} [c1].",
                "cites": ["c1"],
            }
        return {"text": "Analysis complete [c1].", "cites": ["c1"]}

    def _strategy_draft(self, prompt: str) -> dict[str, Any]:
        ph_match = re.search(r"PLACEHOLDERS:\s*(\[.*?\])", prompt)
        placeholders: list[str] = json.loads(ph_match.group(1)) if ph_match else []
        cite_match = re.search(r"ALLOWED_CITES:\s*(\[.*?\])", prompt)
        cites: list[str] = json.loads(cite_match.group(1)) if cite_match else []
        first_ph = f"{{{{{placeholders[0]}}}}}" if placeholders else "the observed baseline"
        first_cite = cites[0] if cites else "c1"
        return {
            "answer_text": (
                f"Based on {first_ph} [{first_cite}], prioritize targeted retention outreach."
            ),
            "cites": [first_cite] if cites else [],
            "decision": "Select Q4 retention intervention.",
            "options": [
                {
                    "name": "Proactive CSM outreach",
                    "effect": "-0.8pp churn",
                    "cost": "$45,000",
                    "time_to_impact": "30 days",
                },
                {
                    "name": "Usage-gated renewal discount",
                    "effect": "-1.1pp churn",
                    "cost": "$120,000",
                    "time_to_impact": "60 days",
                },
            ],
            "recommendation": "Proactive CSM outreach",
            "reasoning": [
                f"Targets accounts driving {first_ph} without discounting ACV."
            ],
            "risks": ["CSM bandwidth requires weekly prioritization."],
            "flips_if": ["Segment churn exceeds threshold in next monthly review."],
            "next_30_days": ["Assign at-risk accounts to senior CSMs within one week."],
        }


def get_llm_client() -> LLMClient:
    settings = get_settings()
    if settings.esa_llm_provider == "openai" and settings.esa_llm_api_key:
        return OpenAICompatibleLLMClient(api_key=settings.esa_llm_api_key)
    return StubLLMClient()
