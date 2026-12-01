import asyncio
import uuid
from pathlib import Path
from typing import Any

import yaml
from esa.agents.search import hybrid_search
from esa.config import get_settings
from esa.db import SessionLocal, set_tenant_context
from esa.models import Chunk, File, Tenant
from sqlalchemy import text
from tests.support.fake_embeddings import FakeEmbeddingProvider


def test_docs_hybrid_retrieval_recall_at_5() -> None:
    root = Path(__file__).resolve().parents[3]
    data: dict[str, Any] = yaml.safe_load(
        (root / "evals" / "golden" / "docs.yaml").read_text(encoding="utf-8")
    )
    corpus: list[dict[str, str]] = data["corpus"]
    cases: list[dict[str, str]] = data["cases"]
    assert len(cases) >= 40

    tenant_id = uuid.uuid4()
    embedder = FakeEmbeddingProvider(get_settings().embedding_dim)
    doc_id_to_file_id: dict[str, str] = {}

    with SessionLocal() as db:
        db.add(Tenant(id=tenant_id, name="DocsEval"))
        db.flush()
        set_tenant_context(db, tenant_id)
        vecs = embedder.embed_sync([d["text"] for d in corpus])
        for doc, vec in zip(corpus, vecs, strict=True):
            fid = uuid.uuid4()
            doc_id_to_file_id[doc["doc_id"]] = str(fid)
            db.add(
                File(
                    id=fid,
                    tenant_id=tenant_id,
                    name=f"{doc['doc_id']}.pdf",
                    mime="application/pdf",
                    bytes=len(doc["text"]),
                    status="ready",
                    storage_path=f"{tenant_id}/{doc['doc_id']}.pdf",
                )
            )
            db.flush()
            db.add(
                Chunk(
                    id=uuid.uuid4(),
                    tenant_id=tenant_id,
                    file_id=fid,
                    page=1,
                    span_start=0,
                    span_end=len(doc["text"]),
                    text=doc["text"],
                    embedding=vec,
                    acl_groups=["all"],
                )
            )
        db.commit()

    try:
        async def _eval() -> float:
            hits = 0
            for case in cases:
                res = await hybrid_search(
                    tenant_id=tenant_id,
                    query=case["question"],
                    user_groups=["all"],
                    embedder=embedder,
                    top_k=5,
                )
                expected_fid = doc_id_to_file_id[case["expect_doc"]]
                if any(p.file_id == expected_fid for p in res):
                    hits += 1
            return hits / len(cases)

        recall_at_5 = asyncio.run(_eval())
        assert recall_at_5 >= 0.85, f"recall@5 was {recall_at_5:.2%} (< 85%)"
    finally:
        with SessionLocal() as db:
            db.execute(text("DELETE FROM tenants WHERE id = :tid"), {"tid": tenant_id})
            db.commit()
