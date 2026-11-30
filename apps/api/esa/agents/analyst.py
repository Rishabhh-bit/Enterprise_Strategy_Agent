import json
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel

from esa.agents.base import AgentOutput, RunContext
from esa.blocks import Citation, ExhibitBlock
from esa.config import get_settings
from esa.llm import LLMClient, get_llm_client
from esa.sandbox import SandboxResult, execute_s3_parquet_sql, execute_sandboxed_sql
from esa.storage import get_s3_client

PROMPT_PATH = Path(__file__).resolve().parent.parent / "prompts" / "analyst_v1.md"


class ScalarSpec(BaseModel):
    name: str
    expr: str


class PlanStep(BaseModel):
    id: str
    purpose: str
    sql: str
    scalars: list[ScalarSpec] = []


class AnalystPlan(BaseModel):
    steps: list[PlanStep]


class ExhibitChoice(BaseModel):
    kind: Literal["line", "bar", "pie", "scatter", "heatmap", "funnel", "waterfall", "table"]
    encoding: dict[str, Any]
    caption: str


@dataclass
class ExecutedResult:
    result_id: str
    step_id: str
    sql: str
    columns: list[str]
    rows: list[dict[str, Any]]
    preview: list[dict[str, Any]]
    row_count: int
    scalars: dict[str, Any] = field(default_factory=dict)


class AnalystAgent:
    name = "analyst"

    def __init__(self, llm: LLMClient | None = None) -> None:
        self._llm = llm or get_llm_client()

    async def run(self, ctx: RunContext, inputs: dict[str, Any]) -> AgentOutput:
        settings = get_settings()
        question = str(inputs.get("question", ""))
        history = str(inputs.get("history", ""))
        schemas: dict[str, list[dict[str, Any]]] = inputs.get("schemas", {})
        s3_keys: dict[str, str] = inputs.get("s3_parquet_keys", {})
        local_tables: dict[str, Path] | None = ctx.local_tables

        system_prompt = PROMPT_PATH.read_text(encoding="utf-8")
        schema_lines: list[str] = []
        for tbl_name, cols in schemas.items():
            col_desc = ", ".join(f"{c['column_name']} ({c['dtype']})" for c in cols)
            schema_lines.append(f"TABLE {tbl_name}: {col_desc}")

        history_prefix = f"HISTORY:\n{history}\n" if history else ""
        user_prompt = "\n".join(schema_lines) + f"\n{history_prefix}QUESTION: {question}"
        plan, tin, tout = await self._llm.complete_json(
            model=settings.esa_model_analyst,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            schema=AnalystPlan,
        )

        results: dict[str, ExecutedResult] = {}
        exhibits: list[ExhibitBlock] = []
        citations: dict[str, Citation] = {}
        total_rows_used = 0

        for idx, step in enumerate(plan.steps, start=1):
            if ctx.cancelled():
                break

            res = self._run_sql(step.sql, local_tables, s3_keys)
            total_rows_used += res.row_count

            # Compute requested scalars in SQL via DuckDB over the step query
            scalars: dict[str, Any] = {}
            if step.scalars:
                scalar_select = ", ".join(f"({s.expr}) AS {s.name}" for s in step.scalars)
                scalar_sql = f"WITH _base AS ({step.sql}) SELECT {scalar_select} FROM _base"
                scalar_res = self._run_sql(scalar_sql, local_tables, s3_keys)
                if scalar_res.rows:
                    scalars = dict(scalar_res.rows[0])
            elif res.rows:
                scalars = dict(res.rows[0])

            result_id = str(uuid.uuid4())
            results[step.id] = ExecutedResult(
                result_id=result_id,
                step_id=step.id,
                sql=step.sql,
                columns=res.columns,
                rows=res.rows,
                preview=res.preview,
                row_count=res.row_count,
                scalars=scalars,
            )

            cite_id = f"c{idx}"
            citations[cite_id] = Citation(
                id=cite_id,
                kind="query",
                result_id=result_id,
                sql=step.sql,
                row_count=res.row_count,
            )

            exhibit_prompt = (
                f"QUESTION: {question}\n"
                f"COLUMNS: {json.dumps(res.columns)}\n"
                f"ROW_COUNT: {res.row_count}"
            )
            choice, e_in, e_out = await self._llm.complete_json(
                model=settings.esa_model_analyst,
                system_prompt=system_prompt,
                user_prompt=exhibit_prompt,
                schema=ExhibitChoice,
            )
            tin += e_in
            tout += e_out

            # Validate encoding keys against result columns
            valid_encoding = {
                k: v for k, v in choice.encoding.items() if str(v) in res.columns
            }
            if not valid_encoding and res.columns:
                valid_encoding = {"x": res.columns[0]}
                if len(res.columns) > 1:
                    valid_encoding["y"] = res.columns[1]

            exhibits.append(
                ExhibitBlock(
                    type="exhibit",
                    kind=choice.kind,
                    result_id=result_id,
                    encoding=valid_encoding,
                    caption=choice.caption,
                )
            )

        caveats = [
            f"Queried {len(schemas)} table(s); {total_rows_used} result row(s) returned.",
        ]

        return AgentOutput(
            data={
                "results": results,
                "exhibits": exhibits,
                "citations": citations,
                "caveats": caveats,
            },
            tokens_in=tin,
            tokens_out=tout,
            prompt_version="analyst_v1",
        )

    def _run_sql(
        self,
        sql: str,
        local_tables: dict[str, Path] | None,
        s3_keys: dict[str, str],
    ) -> SandboxResult:
        if local_tables is not None:
            return execute_sandboxed_sql(sql, local_tables)
        settings = get_settings()
        return execute_s3_parquet_sql(sql, s3_keys, get_s3_client(), settings.s3_bucket)
