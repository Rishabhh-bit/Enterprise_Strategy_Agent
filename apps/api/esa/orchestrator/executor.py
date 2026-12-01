import asyncio
import json
import re
import time
import uuid
from collections.abc import AsyncGenerator, Callable
from pathlib import Path
from typing import Any

from pydantic import BaseModel
from sqlalchemy import select

from esa.agents.analyst import AnalystAgent, ExecutedResult
from esa.agents.base import RunContext
from esa.blocks import (
    AnswerBlock,
    Block,
    CaveatsBlock,
    Citation,
    ExhibitBlock,
    FiguresBlock,
    TraceBlock,
    TraceStep,
    validate_block_order,
)
from esa.config import get_settings
from esa.db import SessionLocal, set_tenant_context
from esa.grounding import ground_with_retry
from esa.llm import get_llm_client
from esa.models import File, Message, Result, Run, RunStep, TableProfile
from esa.orchestrator.graphs import build_graph
from esa.orchestrator.memory import build_thread_history_summary
from esa.orchestrator.router import route_question


class GroundedNarrative(BaseModel):
    text: str
    cites: list[str] = []


def _table_alias(filename: str) -> str:
    stem = Path(filename).stem.lower()
    alias = re.sub(r"[^a-z0-9_]", "_", stem)
    if not alias or alias[0].isdigit():
        alias = f"t_{alias}"
    return alias


async def execute_analysis_run(
    run_id: uuid.UUID,
    thread_id: uuid.UUID,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    user_email: str,
    user_role: str,
    question: str,
    scope: dict[str, Any],
    is_cancelled: Callable[[], bool],
) -> AsyncGenerator[tuple[str, dict[str, Any]], None]:
    t_start = time.perf_counter()
    llm = get_llm_client()
    settings = get_settings()

    # Load scoped tabular files and their profiles
    schemas: dict[str, list[dict[str, Any]]] = {}
    s3_parquet_keys: dict[str, str] = {}
    scoped_ids = {str(fid) for fid in scope.get("file_ids", [])}

    with SessionLocal() as db:
        history_summary = build_thread_history_summary(db, tenant_id, thread_id)
        set_tenant_context(db, tenant_id)
        files = db.scalars(
            select(File).where(File.tenant_id == tenant_id, File.status == "ready")
        ).all()
        for f in files:
            if not f.parquet_path:
                continue
            if scoped_ids and str(f.id) not in scoped_ids:
                continue
            alias = _table_alias(f.name)
            s3_parquet_keys[alias] = f.parquet_path
            profs = db.scalars(
                select(TableProfile).where(TableProfile.file_id == f.id)
            ).all()
            schemas[alias] = [
                {
                    "column_name": p.column_name,
                    "dtype": p.dtype,
                    "is_pii": p.is_pii,
                }
                for p in profs
            ]

    # 1. Router
    t_r0 = time.perf_counter()
    decision, r_in, r_out = await route_question(question, llm=llm, history=history_summary)
    r_ms = int((time.perf_counter() - t_r0) * 1000)

    intent_types: set[str] = {str(i.type) for i in decision.intents}
    graph = build_graph(intent_types, has_documents=False)
    if not graph:
        graph = build_graph({"data_analysis"}, has_documents=False)

    with SessionLocal() as db:
        set_tenant_context(db, tenant_id)
        r = db.scalars(select(Run).where(Run.id == run_id)).first()
        if r is not None:
            r.route = {
                "thread_id": str(thread_id),
                "decision": decision.model_dump(),
            }
            r.status = "running"
        db.add(
            RunStep(
                id=uuid.uuid4(),
                tenant_id=tenant_id,
                run_id=run_id,
                agent="router",
                input={"question": question},
                output={"decision": decision.model_dump(), "prompt_version": "router_v1"},
                ms=r_ms,
                tokens_in=r_in,
                tokens_out=r_out,
            )
        )
        db.commit()

    yield (
        "plan",
        {
            "route": decision.model_dump(),
            "graph": [{"agent": n.agent, "deps": list(n.deps)} for n in graph],
        },
    )
    yield ("step_start", {"agent": "router", "label": "Routing query"})
    yield (
        "step_done",
        {"agent": "router", "ms": r_ms, "detail": ", ".join(sorted(intent_types)) or "analysis"},
    )

    if is_cancelled():
        yield ("error", {"code": "cancelled", "message": "Run cancelled", "retriable": False})
        return

    trace_steps: list[TraceStep] = [
        TraceStep(agent="router", ms=r_ms, detail=", ".join(sorted(intent_types)) or "analysis")
    ]

    # 2. Analyst node
    analyst_node = next((n for n in graph if n.agent == "analyst"), graph[0])
    yield ("step_start", {"agent": "analyst", "label": "Analyzing datasets"})

    ctx = RunContext(
        tenant_id=tenant_id,
        user_id=user_id,
        user_email=user_email,
        user_role=user_role,
        thread_id=thread_id,
        run_id=run_id,
        scope=scope,
        cancelled=is_cancelled,
    )
    analyst = AnalystAgent(llm=llm)

    t_a0 = time.perf_counter()
    analyst_out = None
    last_err: Exception | None = None
    for _attempt in range(analyst_node.retries + 1):
        try:
            analyst_out = await asyncio.wait_for(
                analyst.run(
                    ctx,
                    {
                        "question": question,
                        "history": history_summary,
                        "schemas": schemas,
                        "s3_parquet_keys": s3_parquet_keys,
                    },
                ),
                timeout=analyst_node.timeout_s,
            )
            break
        except Exception as exc:
            last_err = exc
    a_ms = int((time.perf_counter() - t_a0) * 1000)

    if analyst_out is None:
        yield (
            "error",
            {
                "code": "analyst_failed",
                "message": f"Analysis failed: {last_err}",
                "retriable": True,
            },
        )
        return

    if is_cancelled():
        yield ("error", {"code": "cancelled", "message": "Run cancelled", "retriable": False})
        return

    results: dict[str, ExecutedResult] = analyst_out.data["results"]
    exhibits: list[ExhibitBlock] = analyst_out.data["exhibits"]
    citations: dict[str, Citation] = analyst_out.data["citations"]
    caveats_items: list[str] = list(analyst_out.data["caveats"])

    # Persist results rows in DB so /results/{id}/rows works
    with SessionLocal() as db:
        set_tenant_context(db, tenant_id)
        for res in results.values():
            db.add(
                Result(
                    id=uuid.UUID(res.result_id),
                    tenant_id=tenant_id,
                    run_id=run_id,
                    sql=res.sql,
                    row_count=res.row_count,
                    preview=res.preview,
                )
            )
        db.add(
            RunStep(
                id=uuid.uuid4(),
                tenant_id=tenant_id,
                run_id=run_id,
                agent="analyst",
                input={"question": question, "tables": list(schemas.keys())},
                output={
                    "result_ids": [r.result_id for r in results.values()],
                    "prompt_version": analyst_out.prompt_version,
                },
                ms=a_ms,
                tokens_in=analyst_out.tokens_in,
                tokens_out=analyst_out.tokens_out,
            )
        )
        db.commit()

    total_rows = sum(r.row_count for r in results.values())
    analyst_detail = f"{len(results)} queries, {total_rows} rows"
    trace_steps.append(TraceStep(agent="analyst", ms=a_ms, detail=analyst_detail))
    yield ("step_done", {"agent": "analyst", "ms": a_ms, "detail": analyst_detail})

    for cit in citations.values():
        yield ("evidence", cit.model_dump())

    # 3. Grounded narrative
    placeholders = [
        f"{step_id}.{k}"
        for step_id, res in results.items()
        for k in res.scalars
    ]
    nar_prompt = (
        f"QUESTION: {question}\n"
        f"PLACEHOLDERS: {json.dumps(placeholders)}\n"
        f"CITATIONS: {json.dumps(list(citations.keys()))}"
    )
    nar, _n_in, _n_out = await llm.complete_json(
        model=settings.esa_model_analyst,
        system_prompt=(
            "Write a 1-2 sentence factual answer using only "
            "{{result_id.field}} placeholders and [c1] citations."
        ),
        user_prompt=nar_prompt,
        schema=GroundedNarrative,
    )

    grounding_failures: list[str] = []

    async def _reprompt(err: str) -> str:
        retry_nar, _, _ = await llm.complete_json(
            model=settings.esa_model_analyst,
            system_prompt="Fix the grounding error. Use only {{result_id.field}} placeholders.",
            user_prompt=f"ERROR: {err}\n{nar_prompt}",
            schema=GroundedNarrative,
        )
        return retry_nar.text

    grounded_text, fallback_figs, fallback_caveat = await ground_with_retry(
        nar.text,
        results,
        _reprompt,
        on_failure=grounding_failures.append,
    )
    if grounding_failures:
        with SessionLocal() as db:
            set_tenant_context(db, tenant_id)
            db.add(
                RunStep(
                    id=uuid.uuid4(),
                    tenant_id=tenant_id,
                    run_id=run_id,
                    agent="grounding",
                    input={"initial_text": nar.text},
                    output={"failures": grounding_failures},
                    ms=0,
                    tokens_in=0,
                    tokens_out=0,
                )
            )
            db.commit()

    if fallback_caveat:
        caveats_items.append(fallback_caveat)

    total_ms = int((time.perf_counter() - t_start) * 1000)

    blocks: list[Block] = [
        AnswerBlock(
            type="answer",
            text=grounded_text if grounded_text is not None else "See computed figures below.",
            cites=nar.cites if grounded_text is not None else [],
        )
    ]
    if fallback_figs is not None:
        blocks.append(fallback_figs)
    elif placeholders and len(placeholders) >= 2:
        # Build FiguresBlock from first 2..4 scalars
        fig_items = []
        for res in results.values():
            for k, v in res.scalars.items():
                fig_items.append({"label": k.replace("_", " "), "value": str(v)})
                if len(fig_items) == 4:
                    break
            if len(fig_items) == 4:
                break
        if len(fig_items) >= 2:
            blocks.append(FiguresBlock.model_validate({"type": "figures", "items": fig_items}))

    blocks.extend(exhibits)
    blocks.append(CaveatsBlock(type="caveats", items=caveats_items))
    blocks.append(TraceBlock(type="trace", steps=trace_steps, total_ms=total_ms, cost_usd=0.0))

    validate_block_order(blocks)

    for b in blocks:
        yield ("block", b.model_dump())

    assistant_msg_id = uuid.uuid4()
    with SessionLocal() as db:
        set_tenant_context(db, tenant_id)
        db.add(
            Message(
                id=assistant_msg_id,
                tenant_id=tenant_id,
                thread_id=thread_id,
                role="assistant",
                blocks=[b.model_dump() for b in blocks],
                citations={k: v.model_dump() for k, v in citations.items()},
            )
        )
        r = db.scalars(select(Run).where(Run.id == run_id)).first()
        if r is not None:
            r.status = "done"
            r.latency_ms = total_ms
        db.commit()

    yield ("done", {"message_id": str(assistant_msg_id)})
