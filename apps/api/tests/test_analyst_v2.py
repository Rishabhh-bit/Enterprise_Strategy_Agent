from __future__ import annotations

import asyncio
import uuid
from pathlib import Path
from typing import Any, TypeVar

import pyarrow as pa
import pyarrow.parquet as pq
from esa.agents.analyst import AnalystAgent, AnalystPlan, ExhibitChoice, PlanStep
from esa.agents.base import RunContext
from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class _RetryFakeLLM:
    def __init__(self) -> None:
        self.prompts: list[str] = []
        self.plan_calls = 0

    async def complete_json(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        schema: type[T],
    ) -> tuple[T, int, int]:
        self.prompts.append(user_prompt)
        if schema is AnalystPlan:
            self.plan_calls += 1
            return (
                schema.model_validate(
                    {
                        "steps": [
                            {
                                "id": "m1",
                                "purpose": "Bad column first",
                                "sql": "SELECT nonexistent_col FROM sales",
                                "scalars": [],
                            }
                        ]
                    }
                ),
                50,
                20,
            )
        if schema is PlanStep:
            assert "ERROR:" in user_prompt
            return (
                schema.model_validate(
                    {
                        "id": "m1",
                        "purpose": "Fixed query",
                        "sql": "SELECT segment, SUM(mrr) AS total_mrr FROM sales GROUP BY segment",
                        "scalars": [{"name": "total_mrr", "expr": "SUM(total_mrr)"}],
                    }
                ),
                60,
                25,
            )
        assert schema is ExhibitChoice
        return (
            schema.model_validate(
                {
                    "kind": "bar",
                    "encoding": {"x": "segment", "y": "total_mrr"},
                    "caption": "Exhibit 1. MRR by segment.",
                }
            ),
            20,
            10,
        )


class _CannotAnswerLLM:
    async def complete_json(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        schema: type[T],
    ) -> tuple[T, int, int]:
        assert schema is AnalystPlan
        return (
            schema.model_validate(
                {
                    "cannot_answer": True,
                    "missing_reason": "No NPS score column exists in sales.",
                    "steps": [],
                }
            ),
            30,
            15,
        )


class _SanityFakeLLM:
    def __init__(self, sql: str) -> None:
        self.sql = sql

    async def complete_json(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        schema: type[T],
    ) -> tuple[T, int, int]:
        if schema is AnalystPlan:
            return (
                schema.model_validate(
                    {"steps": [{"id": "m1", "purpose": "test", "sql": self.sql, "scalars": []}]}
                ),
                10,
                10,
            )
        return (
            schema.model_validate({"kind": "table", "encoding": {}, "caption": "Exhibit 1."}),
            10,
            10,
        )


def _write_parquet(tmp_path: Path, name: str, data: dict[str, list[Any]]) -> Path:
    path = tmp_path / f"{name}.parquet"
    pq.write_table(pa.table(data), path)
    return path


def _ctx(local_tables: dict[str, Path]) -> RunContext:
    return RunContext(
        tenant_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        user_email="analyst@acme.test",
        user_role="Analyst",
        thread_id=uuid.uuid4(),
        run_id=uuid.uuid4(),
        scope={},
        cancelled=lambda: False,
        local_tables=local_tables,
    )


def test_analyst_v2_prompt_and_sql_retry(tmp_path: Path) -> None:
    p = _write_parquet(
        tmp_path,
        "sales",
        {"segment": ["Enterprise", "SMB"], "mrr": [1000, 200], "email": ["a@x.com", "b@x.com"]},
    )
    llm = _RetryFakeLLM()
    agent = AnalystAgent(llm=llm)
    out = asyncio.run(
        agent.run(
            _ctx({"sales": p}),
            {
                "question": "Total MRR by segment?",
                "history": "User asked about Q3.",
                "table_row_counts": {"sales": 2},
                "schemas": {
                    "sales": [
                        {
                            "column_name": "segment",
                            "dtype": "string",
                            "null_rate": 0.0,
                            "distinct_count": 2,
                            "min_value": "Enterprise",
                            "max_value": "SMB",
                            "is_pii": False,
                            "samples": ["Enterprise", "SMB"],
                            "description": "Customer tier",
                        },
                        {
                            "column_name": "mrr",
                            "dtype": "int64",
                            "null_rate": 0.0,
                            "distinct_count": 2,
                            "min_value": "200",
                            "max_value": "1000",
                            "is_pii": False,
                        },
                        {
                            "column_name": "email",
                            "dtype": "string",
                            "null_rate": 0.0,
                            "distinct_count": 2,
                            "is_pii": True,
                            "samples": ["a@x.com"],
                        },
                    ]
                },
            },
        )
    )
    assert out.data["cannot_answer"] is False
    assert out.data["results"]["m1"].scalars["total_mrr"] == 1200
    # Prompt included rich metadata & history, but masked PII samples
    first_prompt = llm.prompts[0]
    assert "Customer tier" in first_prompt
    assert "null=0.0%" in first_prompt
    assert "a@x.com" not in first_prompt
    assert "User asked about Q3." in first_prompt


def test_analyst_v2_cannot_answer_never_falls_back_to_count(tmp_path: Path) -> None:
    p = _write_parquet(tmp_path, "sales", {"segment": ["SMB"], "mrr": [200]})
    agent = AnalystAgent(llm=_CannotAnswerLLM())
    out = asyncio.run(
        agent.run(
            _ctx({"sales": p}),
            {
                "question": "What is our average NPS score?",
                "schemas": {"sales": [{"column_name": "segment", "dtype": "string"}]},
            },
        )
    )
    assert out.data["cannot_answer"] is True
    assert "NPS" in out.data["missing_reason"]
    assert out.data["results"] == {}


def test_analyst_v2_sanity_checks_empty_all_null_and_fanout(tmp_path: Path) -> None:
    p1 = _write_parquet(tmp_path, "a", {"id": [1, 1], "v": [None, None]})
    p2 = _write_parquet(tmp_path, "b", {"id": [1, 1], "w": [10, 20]})

    # Empty result
    out_empty = asyncio.run(
        AnalystAgent(llm=_SanityFakeLLM("SELECT * FROM a WHERE id = 999")).run(
            _ctx({"a": p1}),
            {"question": "q", "schemas": {"a": [{"column_name": "id", "dtype": "int64"}]}},
        )
    )
    assert any("0 rows" in c for c in out_empty.data["caveats"])

    # All-null result
    out_null = asyncio.run(
        AnalystAgent(llm=_SanityFakeLLM("SELECT v FROM a")).run(
            _ctx({"a": p1}),
            {"question": "q", "schemas": {"a": [{"column_name": "v", "dtype": "null"}]}},
        )
    )
    assert any("all-null" in c for c in out_null.data["caveats"])

    # Join fan-out (2x2 = 4 > max(2, 2))
    out_fan = asyncio.run(
        AnalystAgent(llm=_SanityFakeLLM("SELECT a.id, b.w FROM a JOIN b ON a.id = b.id")).run(
            _ctx({"a": p1, "b": p2}),
            {
                "question": "q",
                "table_row_counts": {"a": 2, "b": 2},
                "schemas": {
                    "a": [{"column_name": "id", "dtype": "int64"}],
                    "b": [{"column_name": "id", "dtype": "int64"}],
                },
            },
        )
    )
    assert any("fan-out" in c for c in out_fan.data["caveats"])
