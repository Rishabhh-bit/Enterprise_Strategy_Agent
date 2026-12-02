from __future__ import annotations

import json
import re
import time
import uuid
from collections.abc import AsyncGenerator, Callable
from pathlib import Path
from typing import Any, Literal, cast

from pydantic import BaseModel
from sqlalchemy import func, select

from esa.agents.analyst import AnalystAgent, ExecutedResult
from esa.agents.base import AgentOutput, RunContext
from esa.agents.research import ResearchAgent
from esa.agents.search import SearchAgent
from esa.agents.strategy import StrategyAgent
from esa.blocks import (
    AnswerBlock,
    Block,
    BriefBlock,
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
from esa.llm import get_llm_client, model_for_role
from esa.llm.pricing import compute_cost_usd
from esa.models import (
    Chunk,
    Dataset,
    File,
    Message,
    Result,
    Run,
    RunStep,
    TableProfile,
    Tenant,
    Thread,
)
from esa.orchestrator.dag import DagCancelledError, run_dag
from esa.orchestrator.graphs import build_graph
from esa.orchestrator.memory import build_thread_history_summary
from esa.orchestrator.router import route_question


class GroundedNarrative(BaseModel):
    text: str
    cites: list[str] = []


class AutoThreadTitle(BaseModel):
    title: str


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
    analyst_model = settings.esa_model_analyst or model_for_role("analyst")

    schemas: dict[str, list[dict[str, Any]]] = {}
    s3_parquet_keys: dict[str, str] = {}
    scoped_ids = {str(fid) for fid in scope.get("file_ids", [])}
    has_documents = False
    workspace_context = ""
    disable_external_research = False

    with SessionLocal() as db:
        history_summary = build_thread_history_summary(db, tenant_id, thread_id)
        tenant_row = db.scalars(select(Tenant).where(Tenant.id == tenant_id)).first()
        if tenant_row:
            if tenant_row.workspace_context:
                workspace_context = tenant_row.workspace_context[:500]
            disable_external_research = bool(tenant_row.disable_external_research)
        set_tenant_context(db, tenant_id)
        datasets = db.scalars(
            select(Dataset).where(Dataset.tenant_id == tenant_id)
        ).all()
        alias_by_file_id = {
            ds.current_file_id: ds.alias for ds in datasets if ds.current_file_id is not None
        }
        files = db.scalars(
            select(File).where(File.tenant_id == tenant_id, File.status == "ready")
        ).all()
        for f in files:
            if scoped_ids and str(f.id) not in scoped_ids:
                continue
            if not f.parquet_path:
                has_documents = True
                continue
            alias = alias_by_file_id.get(f.id) or _table_alias(f.name)
            s3_parquet_keys[alias] = f.parquet_path
            profs = db.scalars(
                select(TableProfile).where(
                    TableProfile.tenant_id == tenant_id, TableProfile.file_id == f.id
                )
            ).all()
            schemas[alias] = [
                {
                    "column_name": p.column_name,
                    "dtype": p.dtype,
                    "null_rate": p.null_rate,
                    "distinct_count": p.distinct_count,
                    "min_value": p.min_value,
                    "max_value": p.max_value,
                    "is_pii": p.is_pii,
                    "description": p.description,
                }
                for p in profs
            ]
        if not has_documents:
            has_documents = (
                db.scalars(select(Chunk.id).where(Chunk.tenant_id == tenant_id).limit(1)).first()
                is not None
            )

    if not s3_parquet_keys and not has_documents:
        yield (
            "plan",
            {"route": {"intents": []}, "graph": [{"agent": "router", "deps": []}]},
        )
        if is_cancelled():
            yield ("error", {"code": "cancelled", "message": "Run cancelled", "retriable": False})
            return
        yield ("step_start", {"agent": "router", "label": "Checking workspace sources"})
        r_ms = max(1, int((time.perf_counter() - t_start) * 1000))
        yield ("step_done", {"agent": "router", "ms": r_ms, "detail": "no ready sources"})
        blocks: list[Block] = [
            AnswerBlock(
                type="answer",
                text=(
                    "No sources are ready in this workspace yet. "
                    "Add a data file or document in Sources to ask questions."
                ),
                cites=[],
            ),
            CaveatsBlock(type="caveats", items=["No ready datasets or documents in workspace."]),
            TraceBlock(
                type="trace",
                steps=[TraceStep(agent="router", ms=r_ms, detail="no ready sources")],
                total_ms=r_ms,
                cost_usd=0.0,
            ),
        ]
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
                    citations={},
                )
            )
            r = db.scalars(select(Run).where(Run.id == run_id)).first()
            if r is not None:
                r.status = "done"
                r.latency_ms = r_ms
            db.commit()
        yield ("done", {"message_id": str(assistant_msg_id)})
        return

    # 1. Router
    router_model = settings.esa_model_router or model_for_role("router")
    t_r0 = time.perf_counter()
    decision, r_in, r_out = await route_question(question, llm=llm, history=history_summary)
    r_ms = int((time.perf_counter() - t_r0) * 1000)
    r_cost = compute_cost_usd(router_model, r_in, r_out)
    total_cost_usd = r_cost

    intent_types: set[str] = {str(i.type) for i in decision.intents}
    graph = build_graph(intent_types, has_documents=has_documents)
    if not graph:
        default_intents = {"data_analysis"} if s3_parquet_keys else {"search_retrieval"}
        graph = build_graph(default_intents, has_documents=has_documents)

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
                cost_usd=r_cost,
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
        {
            "agent": "router",
            "ms": r_ms,
            "detail": ", ".join(sorted(intent_types)) or "data_analysis",
        },
    )

    if is_cancelled():
        yield ("error", {"code": "cancelled", "message": "Run cancelled", "retriable": False})
        return

    trace_steps: list[TraceStep] = [
        TraceStep(
            agent="router",
            ms=r_ms,
            detail=", ".join(sorted(intent_types)) or "data_analysis",
        )
    ]

    if decision.needs_clarification and decision.clarifying_question:
        total_ms = int((time.perf_counter() - t_start) * 1000)
        clarify_blocks: list[Block] = [
            AnswerBlock(type="answer", text=decision.clarifying_question, cites=[]),
            CaveatsBlock(type="caveats", items=["Clarification requested before running tools."]),
            TraceBlock(type="trace", steps=trace_steps, total_ms=total_ms, cost_usd=0.0),
        ]
        for b in clarify_blocks:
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
                    blocks=[b.model_dump() for b in clarify_blocks],
                    citations={},
                )
            )
            r = db.scalars(select(Run).where(Run.id == run_id)).first()
            if r is not None:
                r.status = "done"
                r.latency_ms = total_ms
            db.commit()
        yield ("done", {"message_id": str(assistant_msg_id)})
        return

    # 2. Execute DAG nodes (Search, Research, Analyst, Strategy)
    emitted_events: list[tuple[str, dict[str, Any]]] = []

    async def _collect_emit(ev: str, data: dict[str, Any]) -> None:
        emitted_events.append((ev, data))

    ctx = RunContext(
        tenant_id=tenant_id,
        user_id=user_id,
        user_email=user_email,
        user_role=user_role,
        thread_id=thread_id,
        run_id=run_id,
        scope=scope,
        emit=_collect_emit,
        cancelled=is_cancelled,
    )

    node_timings: dict[str, int] = {}
    node_outputs: dict[str, AgentOutput] = {}

    async def _run_search() -> AgentOutput:
        t0 = time.perf_counter()
        out = await SearchAgent().run(
            ctx,
            {
                "question": question,
                "user_groups": ["all", user_role.lower()],
                "file_ids": list(scoped_ids) if scoped_ids else None,
            },
        )
        node_timings["search"] = int((time.perf_counter() - t0) * 1000)
        node_outputs["search"] = out
        return out

    async def _run_research() -> AgentOutput:
        if disable_external_research:
            out = AgentOutput(data={"summary": "", "disabled": True})
            node_timings["research"] = 0
            node_outputs["research"] = out
            return out
        t0 = time.perf_counter()
        out = await ResearchAgent().run(ctx, {"question": question})
        node_timings["research"] = int((time.perf_counter() - t0) * 1000)
        node_outputs["research"] = out
        return out

    async def _run_analyst() -> AgentOutput:
        if not s3_parquet_keys:
            out = AgentOutput(
                data={
                    "cannot_answer": True,
                    "missing_reason": "No structured tabular datasets are uploaded.",
                    "results": {},
                    "exhibits": [],
                    "citations": {},
                    "caveats": ["No tabular datasets available for SQL analysis."],
                }
            )
            node_timings["analyst"] = 0
            node_outputs["analyst"] = out
            return out
        t0 = time.perf_counter()
        out = await AnalystAgent(llm=llm).run(
            ctx,
            {
                "question": question,
                "history": history_summary,
                "schemas": schemas,
                "s3_parquet_keys": s3_parquet_keys,
            },
        )
        node_timings["analyst"] = int((time.perf_counter() - t0) * 1000)
        node_outputs["analyst"] = out
        return out

    async def _run_strategy() -> AgentOutput:
        t0 = time.perf_counter()
        a_data = node_outputs.get("analyst", AgentOutput()).data
        s_data = node_outputs.get("search", AgentOutput()).data
        r_data = node_outputs.get("research", AgentOutput()).data
        a_results: dict[str, ExecutedResult] = a_data.get("results", {})
        passages = s_data.get("passages", [])
        findings = r_data.get("findings", [])

        allowed_cites: list[str] = []
        allowed_cites.extend(a_data.get("citations", {}).keys())
        allowed_cites.extend(f"s{idx}" for idx in range(1, len(passages) + 1))
        allowed_cites.extend(r_data.get("citations", {}).keys())

        out = await StrategyAgent(llm=llm).run(
            ctx,
            {
                "question": question,
                "results": a_results,
                "passages": passages,
                "findings": findings,
                "allowed_cites": allowed_cites,
                "workspace_context": workspace_context,
            },
        )
        node_timings["strategy"] = int((time.perf_counter() - t0) * 1000)
        node_outputs["strategy"] = out
        return out

    for n in graph:
        yield ("step_start", {"agent": n.agent, "label": f"Running {n.agent}"})

    try:
        completed = await run_dag(
            graph,
            {
                "search": _run_search,
                "research": _run_research,
                "analyst": _run_analyst,
                "strategy": _run_strategy,
            },
            is_cancelled=is_cancelled,
        )
    except DagCancelledError:
        yield ("error", {"code": "cancelled", "message": "Run cancelled", "retriable": False})
        return

    citations: dict[str, Citation] = {}
    caveats_items: list[str] = []
    results: dict[str, ExecutedResult] = {}
    exhibits: list[ExhibitBlock] = []
    brief_block: BriefBlock | None = None
    strategy_answer: AnswerBlock | None = None

    with SessionLocal() as db:
        set_tenant_context(db, tenant_id)
        for n in graph:
            out = completed[n.agent]
            ms = node_timings.get(n.agent, 0)
            detail = ""
            if n.agent == "search":
                passages = out.data.get("passages", [])
                s_cits: dict[str, Citation] = out.data.get("citations", {})
                for idx, cit in enumerate(s_cits.values(), start=1):
                    sid = f"s{idx}"
                    remapped = cit.model_copy(update={"id": sid})
                    citations[sid] = remapped
                    yield ("evidence", remapped.model_dump())
                detail = f"{len(passages)} passages kept"
            elif n.agent == "research":
                findings = out.data.get("findings", [])
                r_cits: dict[str, Citation] = out.data.get("citations", {})
                for cid, cit in r_cits.items():
                    citations[cid] = cit
                    yield ("evidence", cit.model_dump())
                caveats_items.extend(out.data.get("caveats", []))
                detail = f"{len(findings)} external findings"
            elif n.agent == "analyst":
                results = out.data.get("results", {})
                exhibits = out.data.get("exhibits", [])
                a_cits: dict[str, Citation] = out.data.get("citations", {})
                for cid, cit in a_cits.items():
                    citations[cid] = cit
                    yield ("evidence", cit.model_dump())
                caveats_items.extend(out.data.get("caveats", []))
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
                total_rows = sum(r.row_count for r in results.values())
                detail = f"{len(results)} queries, {total_rows} rows"
            elif n.agent == "strategy":
                brief_block = out.data.get("brief")
                strategy_answer = out.data.get("answer")
                detail = "decision brief generated"

            agent_literal = cast(
                Literal["router", "search", "analyst", "research", "strategy"], n.agent
            )
            step_model = model_for_role(
                cast(Literal["router", "analyst", "strategy", "research"], n.agent)
                if n.agent in ("router", "analyst", "strategy", "research")
                else "router"
            )
            step_cost = compute_cost_usd(step_model, out.tokens_in, out.tokens_out)
            total_cost_usd += step_cost
            db.add(
                RunStep(
                    id=uuid.uuid4(),
                    tenant_id=tenant_id,
                    run_id=run_id,
                    agent=n.agent,
                    input={"question": question},
                    output={"detail": detail, "prompt_version": out.prompt_version},
                    ms=ms,
                    tokens_in=out.tokens_in,
                    tokens_out=out.tokens_out,
                    cost_usd=step_cost,
                )
            )
            trace_steps.append(TraceStep(agent=agent_literal, ms=ms, detail=detail))
            yield ("step_done", {"agent": n.agent, "ms": ms, "detail": detail})
        db.commit()

    # 3. Compose AnswerBlock (from Strategy if it ran, else grounded narrative / cannot_answer)
    placeholders = [f"{step_id}.{k}" for step_id, res in results.items() for k in res.scalars]
    fallback_figs: FiguresBlock | None = None

    if strategy_answer is not None:
        answer_block = strategy_answer
    elif (
        "analyst" in completed
        and completed["analyst"].data.get("cannot_answer")
        and not citations
    ):
        missing = str(completed["analyst"].data.get("missing_reason", "Required data not found."))
        answer_block = AnswerBlock(
            type="answer",
            text=f"Cannot answer from available data: {missing}",
            cites=[],
        )
    else:
        nar_prompt = (
            f"QUESTION: {question}\n"
            f"PLACEHOLDERS: {json.dumps(placeholders)}\n"
            f"CITATIONS: {json.dumps(list(citations.keys()))}"
        )
        nar, n_in, n_out = await llm.complete_json(
            model=analyst_model,
            system_prompt=(
                "Write a 1-2 sentence factual answer using only "
                "{{result_id.field}} placeholders and [c1]/[s1] citations."
            ),
            user_prompt=nar_prompt,
            schema=GroundedNarrative,
        )
        total_cost_usd += compute_cost_usd(analyst_model, n_in, n_out)
        grounding_failures: list[str] = []

        async def _reprompt(err: str) -> str:
            retry_nar, _, _ = await llm.complete_json(
                model=analyst_model,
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

        valid_cites = [c for c in nar.cites if c in citations]
        if not valid_cites and citations:
            valid_cites = [next(iter(citations.keys()))]
        answer_block = AnswerBlock(
            type="answer",
            text=grounded_text if grounded_text is not None else "See computed figures below.",
            cites=valid_cites if grounded_text is not None else [],
        )

    total_ms = int((time.perf_counter() - t_start) * 1000)
    if not caveats_items:
        caveats_items.append("Scoped to workspace sources available at run start.")

    final_blocks: list[Block] = [answer_block]
    if fallback_figs is not None:
        final_blocks.append(fallback_figs)
    elif placeholders and len(placeholders) >= 2:
        fig_items = []
        for res in results.values():
            for k, v in res.scalars.items():
                fig_items.append({"label": k.replace("_", " "), "value": str(v)})
                if len(fig_items) == 4:
                    break
            if len(fig_items) == 4:
                break
        if len(fig_items) >= 2:
            final_blocks.append(
                FiguresBlock.model_validate({"type": "figures", "items": fig_items})
            )

    final_blocks.extend(exhibits)
    if brief_block is not None:
        final_blocks.append(brief_block)
    total_cost_usd = round(total_cost_usd, 6)
    final_blocks.append(CaveatsBlock(type="caveats", items=caveats_items))
    final_blocks.append(
        TraceBlock(type="trace", steps=trace_steps, total_ms=total_ms, cost_usd=total_cost_usd)
    )

    validate_block_order(final_blocks)
    for b in final_blocks:
        yield ("block", b.model_dump())

    auto_title: str | None = None
    try:
        router_model = model_for_role("router")
        if router_model:
            t_out, _, _ = await llm.complete_json(
                model=router_model,
                system_prompt=(
                    "Return a concise 3-6 word title for this analysis thread. "
                    "No punctuation at the end."
                ),
                user_prompt=f"Question: {question}\nAnswer: {answer_block.text[:300]}",
                schema=AutoThreadTitle,
            )
            cleaned = t_out.title.strip().rstrip(".!?")
            if cleaned:
                auto_title = cleaned[:80]
    except Exception:
        auto_title = None
    if not auto_title and question.strip():
        words = question.strip().rstrip("?.!").split()
        auto_title = " ".join(words[:6])[:80]

    assistant_msg_id = uuid.uuid4()
    with SessionLocal() as db:
        set_tenant_context(db, tenant_id)
        db.add(
            Message(
                id=assistant_msg_id,
                tenant_id=tenant_id,
                thread_id=thread_id,
                role="assistant",
                blocks=[b.model_dump() for b in final_blocks],
                citations={k: v.model_dump() for k, v in citations.items()},
            )
        )
        thread_obj = db.scalars(select(Thread).where(Thread.id == thread_id)).first()
        if thread_obj is not None:
            if auto_title and thread_obj.title in ("New thread", "", question.strip()[:60]):
                thread_obj.title = auto_title
            thread_obj.updated_at = func.now()
        r = db.scalars(select(Run).where(Run.id == run_id)).first()
        if r is not None:
            r.status = "done"
            r.latency_ms = total_ms
            r.cost_usd = total_cost_usd
        db.commit()

    yield ("done", {"message_id": str(assistant_msg_id)})
