from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import sqlglot
from pydantic import BaseModel
from sqlglot import exp

from esa.agents.base import AgentOutput, RunContext
from esa.blocks import Citation, ExhibitBlock
from esa.config import get_settings
from esa.llm import LLMClient, get_llm_client, model_for_role
from esa.sandbox import (
    MAX_RESULT_ROWS,
    SandboxError,
    SandboxResult,
    execute_s3_parquet_sql,
    execute_sandboxed_sql,
    validate_sql,
)
from esa.storage import get_s3_client

PROMPT_PATH = Path(__file__).resolve().parent.parent / "prompts" / "analyst_v2.md"
PROMPT_VERSION = "analyst_v2"
MAX_PLAN_STEPS = 4
MAX_SQL_RETRIES = 2


class ScalarSpec(BaseModel):
    name: str
    expr: str


class PlanStep(BaseModel):
    id: str
    purpose: str
    sql: str
    scalars: list[ScalarSpec] = []


class AnalystPlan(BaseModel):
    cannot_answer: bool = False
    missing_reason: str | None = None
    steps: list[PlanStep] = []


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


def _format_column_profile(col: dict[str, Any]) -> str:
    parts = [f"{col['column_name']} ({col['dtype']}"]
    meta: list[str] = []
    if col.get("null_rate") is not None:
        meta.append(f"null={float(col['null_rate']):.1%}")
    if col.get("distinct_count") is not None:
        meta.append(f"distinct={int(col['distinct_count'])}")
    if not col.get("is_pii") and (
        col.get("min_value") is not None or col.get("max_value") is not None
    ):
        meta.append(f"range={col.get('min_value')}..{col.get('max_value')}")
    if col.get("is_pii"):
        meta.append("PII")
    elif col.get("samples"):
        samples = [str(s) for s in list(col["samples"])[:5]]
        meta.append(f"samples={json.dumps(samples)}")
    if col.get("description"):
        meta.append(f"desc={col['description']}")
    if meta:
        parts.append(", " + ", ".join(meta))
    parts.append(")")
    return "".join(parts)


def _extract_tables(sql: str) -> list[str]:
    try:
        parsed = sqlglot.parse_one(sql, read="duckdb")
        ctes = {c.alias_or_name.lower() for c in parsed.find_all(exp.CTE) if c.alias_or_name}
        tables = [
            t.name.lower()
            for t in parsed.find_all(exp.Table)
            if t.name and t.name.lower() not in ctes
        ]
        return list(dict.fromkeys(tables))
    except Exception:
        return []


class AnalystAgent:
    name = "analyst"

    def __init__(self, llm: LLMClient | None = None) -> None:
        self._llm = llm or get_llm_client()

    async def run(self, ctx: RunContext, inputs: dict[str, Any]) -> AgentOutput:
        settings = get_settings()
        model = settings.esa_model_analyst or model_for_role("analyst")
        question = str(inputs.get("question", ""))
        history = str(inputs.get("history", ""))
        schemas: dict[str, list[dict[str, Any]]] = inputs.get("schemas", {})
        table_row_counts: dict[str, int] = inputs.get("table_row_counts", {})
        s3_keys: dict[str, str] = inputs.get("s3_parquet_keys", {})
        local_tables: dict[str, Path] | None = ctx.local_tables

        system_prompt = PROMPT_PATH.read_text(encoding="utf-8")
        schema_lines: list[str] = []
        for tbl_name, cols in schemas.items():
            col_desc = "; ".join(_format_column_profile(c) for c in cols)
            rc_note = (
                f" [{table_row_counts[tbl_name]} rows]" if tbl_name in table_row_counts else ""
            )
            schema_lines.append(f"TABLE {tbl_name}{rc_note}: {col_desc}")

        history_prefix = f"HISTORY:\n{history}\n" if history else ""
        user_prompt = "\n".join(schema_lines) + f"\n{history_prefix}QUESTION: {question}"
        plan, tin, tout = await self._llm.complete_json(
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            schema=AnalystPlan,
        )

        if plan.cannot_answer:
            reason = (
                plan.missing_reason
                or "Required columns or metrics are not present in the available sources."
            )
            return AgentOutput(
                data={
                    "cannot_answer": True,
                    "missing_reason": reason,
                    "results": {},
                    "exhibits": [],
                    "citations": {},
                    "caveats": [f"Cannot answer from available data: {reason}"],
                },
                tokens_in=tin,
                tokens_out=tout,
                prompt_version=PROMPT_VERSION,
            )

        allowed_tables = {k.lower() for k in schemas}
        results: dict[str, ExecutedResult] = {}
        exhibits: list[ExhibitBlock] = []
        citations: dict[str, Citation] = {}
        total_rows_used = 0
        joins_used: list[str] = []
        sanity_warnings: list[str] = []

        for idx, step in enumerate(plan.steps[:MAX_PLAN_STEPS], start=1):
            if ctx.cancelled():
                break

            active_step = step
            res: SandboxResult | None = None
            last_sql_err: str | None = None

            for retry in range(MAX_SQL_RETRIES + 1):
                try:
                    cleaned_sql = validate_sql(active_step.sql, allowed_tables=allowed_tables)
                    # Dry-run with LIMIT 0 before full execution
                    dry_sql = f"WITH _dry AS ({cleaned_sql}) SELECT * FROM _dry LIMIT 0"
                    self._run_sql(dry_sql, local_tables, s3_keys)
                    res = self._run_sql(cleaned_sql, local_tables, s3_keys)
                    active_step = PlanStep(
                        id=active_step.id,
                        purpose=active_step.purpose,
                        sql=cleaned_sql,
                        scalars=active_step.scalars,
                    )
                    last_sql_err = None
                    break
                except (SandboxError, Exception) as exc:
                    last_sql_err = str(exc)
                    if retry < MAX_SQL_RETRIES:
                        fix_prompt = (
                            f"{user_prompt}\n"
                            f"PREVIOUS SQL FAILED: {active_step.sql}\n"
                            f"ERROR: {last_sql_err}\n"
                            "Fix the SQL query and return a corrected PlanStep."
                        )
                        fixed, f_in, f_out = await self._llm.complete_json(
                            model=model,
                            system_prompt=system_prompt,
                            user_prompt=fix_prompt,
                            schema=PlanStep,
                        )
                        tin += f_in
                        tout += f_out
                        active_step = fixed

            if res is None:
                sanity_warnings.append(
                    f"Query {active_step.id} failed after {MAX_SQL_RETRIES} retries: {last_sql_err}"
                )
                continue

            total_rows_used += res.row_count
            tables_in_q = _extract_tables(active_step.sql)
            if len(tables_in_q) > 1:
                joins_used.append(" + ".join(tables_in_q))
                known_counts = [table_row_counts[t] for t in tables_in_q if t in table_row_counts]
                if known_counts and res.row_count > max(known_counts):
                    sanity_warnings.append(
                        f"Join fan-out detected in {active_step.id}: "
                        f"{res.row_count} rows exceeds max input table ({max(known_counts)})."
                    )

            if res.row_count == 0:
                sanity_warnings.append(f"Query {active_step.id} returned 0 rows.")
            elif res.rows and all(all(v is None for v in row.values()) for row in res.rows):
                sanity_warnings.append(f"Query {active_step.id} returned all-null values.")
            if res.row_count >= MAX_RESULT_ROWS:
                sanity_warnings.append(
                    f"Query {active_step.id} reached row cap ({MAX_RESULT_ROWS}); "
                    "results truncated."
                )

            # Compute requested scalars in SQL via DuckDB over the step query
            scalars: dict[str, Any] = {}
            if active_step.scalars:
                scalar_select = ", ".join(f"({s.expr}) AS {s.name}" for s in active_step.scalars)
                scalar_sql = f"WITH _base AS ({active_step.sql}) SELECT {scalar_select} FROM _base"
                scalar_res = self._run_sql(scalar_sql, local_tables, s3_keys)
                if scalar_res.rows:
                    scalars = dict(scalar_res.rows[0])
            elif res.rows:
                scalars = dict(res.rows[0])

            result_id = str(uuid.uuid4())
            results[active_step.id] = ExecutedResult(
                result_id=result_id,
                step_id=active_step.id,
                sql=active_step.sql,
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
                sql=active_step.sql,
                row_count=res.row_count,
            )

            exhibit_prompt = (
                f"QUESTION: {question}\n"
                f"COLUMNS: {json.dumps(res.columns)}\n"
                f"ROW_COUNT: {res.row_count}"
            )
            choice, e_in, e_out = await self._llm.complete_json(
                model=model,
                system_prompt=system_prompt,
                user_prompt=exhibit_prompt,
                schema=ExhibitChoice,
            )
            tin += e_in
            tout += e_out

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

        time_ranges: list[str] = []
        for tbl_name, cols in schemas.items():
            for col in cols:
                cname = str(col.get("column_name", "")).lower()
                if any(tok in cname for tok in ("date", "month", "quarter", "year")) and (
                    col.get("min_value") and col.get("max_value")
                ):
                    time_ranges.append(
                        f"{tbl_name}.{col['column_name']}: {col['min_value']}..{col['max_value']}"
                    )

        caveats = [
            f"Queried {len(schemas)} table(s); {total_rows_used} result row(s) returned.",
        ]
        if joins_used:
            caveats.append(f"Joins used: {', '.join(joins_used)}.")
        if time_ranges:
            caveats.append(f"Time coverage: {'; '.join(time_ranges[:3])}.")
        caveats.extend(sanity_warnings)

        return AgentOutput(
            data={
                "cannot_answer": False,
                "results": results,
                "exhibits": exhibits,
                "citations": citations,
                "caveats": caveats,
            },
            tokens_in=tin,
            tokens_out=tout,
            prompt_version=PROMPT_VERSION,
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
