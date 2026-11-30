import re
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import text

from esa.agents.base import AgentOutput, RunContext
from esa.blocks import Citation
from esa.config import get_settings
from esa.db import SessionLocal, set_tenant_context
from esa.embeddings import EmbeddingProvider, get_embedding_provider

TOKEN_RE = re.compile(r"[a-z0-9]+")


@dataclass(frozen=True)
class RetrievedPassage:
    chunk_id: str
    file_id: str
    page: int
    span: tuple[int, int]
    text: str
    score: float


def _lexical_rerank_score(query: str, passage_text: str) -> float:
    q_tokens = set(TOKEN_RE.findall(query.lower()))
    if not q_tokens:
        return 0.0
    p_tokens = set(TOKEN_RE.findall(passage_text.lower()))
    overlap = len(q_tokens & p_tokens) / len(q_tokens)
    return overlap


async def hybrid_search(
    tenant_id: uuid.UUID,
    query: str,
    user_groups: list[str],
    file_ids: list[str] | None = None,
    embedder: EmbeddingProvider | None = None,
    top_k: int = 8,
) -> list[RetrievedPassage]:
    """Section 7.2: tenant + ACL filter BEFORE ranking, vector + FTS -> RRF -> rerank."""
    provider = embedder or get_embedding_provider()
    q_vec = (await provider.embed([query]))[0]
    vec_literal = "[" + ",".join(f"{x:.6f}" for x in q_vec) + "]"
    groups = user_groups or ["all"]

    file_filter_sql = ""
    params: dict[str, Any] = {
        "tid": str(tenant_id),
        "groups": groups,
        "qvec": vec_literal,
        "qtext": query,
    }
    if file_ids:
        file_filter_sql = "AND file_id = ANY(CAST(:fids AS uuid[]))"
        params["fids"] = file_ids

    with SessionLocal() as db:
        set_tenant_context(db, tenant_id)

        # 1. Top 50 by vector similarity (filtered by tenant + ACL first)
        vec_rows = db.execute(
            text(
                f"""
                SELECT id::text, file_id::text, page, span_start, span_end, text,
                       1.0 - (embedding <=> CAST(:qvec AS vector)) AS sim
                FROM chunks
                WHERE tenant_id = CAST(:tid AS uuid)
                  AND acl_groups && CAST(:groups AS varchar[])
                  {file_filter_sql}
                ORDER BY embedding <=> CAST(:qvec AS vector)
                LIMIT 50
                """
            ),
            params,
        ).all()

        # 2. Top 50 by Postgres full-text search (filtered by tenant + ACL first)
        fts_rows = db.execute(
            text(
                f"""
                SELECT id::text, file_id::text, page, span_start, span_end, text,
                       ts_rank_cd(
                           to_tsvector('english', text),
                           plainto_tsquery('english', :qtext)
                       ) AS rank_score
                FROM chunks
                WHERE tenant_id = CAST(:tid AS uuid)
                  AND acl_groups && CAST(:groups AS varchar[])
                  {file_filter_sql}
                  AND to_tsvector('english', text) @@ plainto_tsquery('english', :qtext)
                ORDER BY rank_score DESC
                LIMIT 50
                """
            ),
            params,
        ).all()

    # 3. Reciprocal Rank Fusion (k = 60)
    rrf_scores: dict[str, float] = {}
    meta: dict[str, tuple[str, int, tuple[int, int], str]] = {}

    for rank, row in enumerate(vec_rows, start=1):
        cid = str(row[0])
        rrf_scores[cid] = rrf_scores.get(cid, 0.0) + 1.0 / (60.0 + rank)
        meta[cid] = (str(row[1]), int(row[2]), (int(row[3]), int(row[4])), str(row[5]))

    for rank, row in enumerate(fts_rows, start=1):
        cid = str(row[0])
        rrf_scores[cid] = rrf_scores.get(cid, 0.0) + 1.0 / (60.0 + rank)
        meta[cid] = (str(row[1]), int(row[2]), (int(row[3]), int(row[4])), str(row[5]))

    top20_ids = sorted(rrf_scores, key=lambda k: rrf_scores[k], reverse=True)[:20]

    # 4. Rerank top 20 and keep up to top_k (default 8)
    reranked: list[RetrievedPassage] = []
    for cid in top20_ids:
        fid, page, span, txt = meta[cid]
        combined = rrf_scores[cid] + 0.05 * _lexical_rerank_score(query, txt)
        reranked.append(
            RetrievedPassage(
                chunk_id=cid,
                file_id=fid,
                page=page,
                span=span,
                text=txt,
                score=round(combined, 6),
            )
        )

    reranked.sort(key=lambda p: p.score, reverse=True)
    return reranked[:top_k]


def format_search_prompt(question: str, passages: list[RetrievedPassage]) -> str:
    docs = "\n".join(
        f'<document id="c{idx}">\n{p.text}\n</document>'
        for idx, p in enumerate(passages, start=1)
    )
    return f"{docs}\n\nQUESTION: {question}"


class SearchAgent:
    name = "search"

    async def run(self, ctx: RunContext, inputs: dict[str, Any]) -> AgentOutput:
        query = str(inputs.get("question", ""))
        user_groups: list[str] = list(inputs.get("user_groups", ["all"]))
        file_ids: list[str] | None = inputs.get("file_ids")
        _ = get_settings()

        passages = await hybrid_search(
            tenant_id=ctx.tenant_id,
            query=query,
            user_groups=user_groups,
            file_ids=file_ids,
        )

        citations: dict[str, Citation] = {}
        for idx, p in enumerate(passages, start=1):
            cid = f"c{idx}"
            cit = Citation(
                id=cid,
                kind="passage",
                file_id=p.file_id,
                page=p.page,
                span=p.span,
            )
            citations[cid] = cit
            if ctx.emit is not None:
                await ctx.emit("evidence", cit.model_dump())

        return AgentOutput(
            data={
                "passages": passages,
                "citations": citations,
                "documents_scanned": len(passages),
            },
            tokens_in=0,
            tokens_out=0,
            prompt_version="search_v1",
        )
