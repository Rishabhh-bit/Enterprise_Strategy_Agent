import asyncio
import uuid
from typing import Any, TypeVar

from esa.agents.base import RunContext
from esa.agents.search import SearchAgent, format_search_prompt
from esa.config import get_settings
from esa.db import SessionLocal, set_tenant_context
from esa.models import Chunk, File, Tenant
from pydantic import BaseModel
from sqlalchemy import text
from tests.support.fake_embeddings import FakeEmbeddingProvider

T = TypeVar("T", bound=BaseModel)


class _DummyAnswer(BaseModel):
    text: str


class _CapturingLLM:
    def __init__(self) -> None:
        self.prompts: list[tuple[str, str]] = []

    async def complete_json(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        schema: type[T],
    ) -> tuple[T, int, int]:
        self.prompts.append((system_prompt, user_prompt))
        return schema.model_validate({"text": "ok"}), 10, 5


def test_acl_blocks_restricted_chunk_from_retrieval_and_prompt() -> None:
    tenant_id = uuid.uuid4()
    pub_file = uuid.uuid4()
    sec_file = uuid.uuid4()
    secret = "PROJECT_ORION_CONFIDENTIAL_42"
    pub_text = "Standard retention outreach policy for Mid-Market accounts."
    sec_text = f"Executive acquisition plan: {secret} targets Q4."

    embedder = FakeEmbeddingProvider(get_settings().embedding_dim)
    vecs = embedder.embed_sync([pub_text, sec_text])

    with SessionLocal() as db:
        db.add(Tenant(id=tenant_id, name="ACLTest"))
        db.flush()
        set_tenant_context(db, tenant_id)
        db.add_all(
            [
                File(
                    id=pub_file,
                    tenant_id=tenant_id,
                    name="public.pdf",
                    mime="application/pdf",
                    bytes=len(pub_text),
                    status="ready",
                    storage_path=f"{tenant_id}/public.pdf",
                ),
                File(
                    id=sec_file,
                    tenant_id=tenant_id,
                    name="exec.pdf",
                    mime="application/pdf",
                    bytes=len(sec_text),
                    status="ready",
                    storage_path=f"{tenant_id}/exec.pdf",
                ),
            ]
        )
        db.flush()
        db.add_all(
            [
                Chunk(
                    id=uuid.uuid4(),
                    tenant_id=tenant_id,
                    file_id=pub_file,
                    page=1,
                    span_start=0,
                    span_end=len(pub_text),
                    text=pub_text,
                    embedding=vecs[0],
                    acl_groups=["all"],
                ),
                Chunk(
                    id=uuid.uuid4(),
                    tenant_id=tenant_id,
                    file_id=sec_file,
                    page=1,
                    span_start=0,
                    span_end=len(sec_text),
                    text=sec_text,
                    embedding=vecs[1],
                    acl_groups=["exec-only"],
                ),
            ]
        )
        db.commit()

    try:
        agent = SearchAgent()
        llm = _CapturingLLM()

        async def _run(groups: list[str]) -> list[Any]:
            ctx = RunContext(
                tenant_id=tenant_id,
                user_id=uuid.uuid4(),
                user_email="analyst@acme.test",
                user_role="Analyst",
                thread_id=uuid.uuid4(),
                run_id=uuid.uuid4(),
            )
            out = await agent.run(
                ctx,
                {"question": "Executive acquisition plan targets Q4", "user_groups": groups},
            )
            passages = out.data["passages"]
            prompt = format_search_prompt("Executive acquisition plan targets Q4", passages)
            await llm.complete_json(
                model="stub",
                system_prompt="Search prompt",
                user_prompt=prompt,
                schema=_DummyAnswer,
            )
            return list(passages)

        # User WITHOUT exec-only group cannot retrieve restricted chunk or see it in prompt
        non_exec_passages = asyncio.run(_run(["all"]))
        assert all(secret not in p.text for p in non_exec_passages)
        assert all(secret not in user_p for _, user_p in llm.prompts)

        # User WITH exec-only group CAN retrieve restricted chunk
        exec_passages = asyncio.run(_run(["all", "exec-only"]))
        assert any(secret in p.text for p in exec_passages)
    finally:
        with SessionLocal() as db:
            db.execute(text("DELETE FROM tenants WHERE id = :tid"), {"tid": tenant_id})
            db.commit()
