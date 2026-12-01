from __future__ import annotations

import asyncio
import uuid
from pathlib import Path
from typing import TypeVar

import pyarrow as pa
import pyarrow.parquet as pq
from esa.agents.analyst import AnalystAgent, AnalystPlan, ExhibitChoice
from esa.agents.base import RunContext
from esa.config import get_settings
from esa.datasets import detect_candidate_join_keys
from esa.db import SessionLocal, set_tenant_context
from esa.ingest.tabular import ingest_tabular_file
from esa.main import app
from esa.models import TableProfile
from esa.storage import ensure_bucket, get_s3_client
from fastapi.testclient import TestClient
from pydantic import BaseModel
from sqlalchemy import select, text

T = TypeVar("T", bound=BaseModel)


class _DictionaryAwareLLM:
    def __init__(self) -> None:
        self.seen_prompt = ""

    async def complete_json(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        schema: type[T],
    ) -> tuple[T, int, int]:
        if schema is AnalystPlan:
            self.seen_prompt = user_prompt
            # Only knows c_17 means Monthly recurring revenue because of data dictionary desc
            assert "desc=Monthly recurring revenue in USD" in user_prompt
            return (
                schema.model_validate(
                    {
                        "steps": [
                            {
                                "id": "m1",
                                "purpose": "Sum MRR using c_17 description",
                                "sql": "SELECT SUM(c_17) AS total_mrr FROM cryptic",
                                "scalars": [{"name": "total_mrr", "expr": "SUM(total_mrr)"}],
                            }
                        ]
                    }
                ),
                20,
                20,
            )
        assert schema is ExhibitChoice
        return (
            schema.model_validate({"kind": "table", "encoding": {}, "caption": "Exhibit 1."}),
            10,
            10,
        )


def test_cryptic_column_c17_answered_once_described(tmp_path: Path) -> None:
    email = f"dict-{uuid.uuid4()}@acme.test"
    client = TestClient(app, base_url="https://testserver")
    signup = client.post("/auth/signup", json={"email": email, "password": "secret-password"})
    assert signup.status_code == 200
    tenant_id = uuid.UUID(signup.json()["tenant_id"])

    try:
        csv_bytes = b"account_id,c_17\na1,420\na2,580\n"
        up = client.post(
            "/files/upload-url",
            json={"name": "cryptic.csv", "mime": "text/csv", "bytes": len(csv_bytes)},
        )
        assert up.status_code == 200
        file_id = uuid.UUID(up.json()["file_id"])
        settings = get_settings()
        ensure_bucket()
        get_s3_client().put_object(
            Bucket=settings.s3_bucket,
            Key=f"{tenant_id}/uploads/{file_id}/cryptic.csv",
            Body=csv_bytes,
        )
        ingest_tabular_file(file_id, tenant_id)

        # User describes cryptic column c_17 via /files/{id}/dictionary
        patch = client.patch(
            f"/files/{file_id}/dictionary",
            json={"descriptions": {"c_17": "Monthly recurring revenue in USD"}},
        )
        assert patch.status_code == 200
        assert patch.json()["updated"] == 1

        detail = client.get(f"/files/{file_id}").json()
        c17_prof = [p for p in detail["profile"] if p["column_name"] == "c_17"][0]
        assert c17_prof["description"] == "Monthly recurring revenue in USD"

        # Upload second table to verify candidate join key detection
        csv2 = b"account_id,plan\na1,Pro\n"
        up2 = client.post(
            "/files/upload-url",
            json={"name": "plans.csv", "mime": "text/csv", "bytes": len(csv2)},
        )
        f2_id = uuid.UUID(up2.json()["file_id"])
        get_s3_client().put_object(
            Bucket=settings.s3_bucket,
            Key=f"{tenant_id}/uploads/{f2_id}/plans.csv",
            Body=csv2,
        )
        ingest_tabular_file(f2_id, tenant_id)
        with SessionLocal() as db:
            set_tenant_context(db, tenant_id)
            candidates = detect_candidate_join_keys(
                db, tenant_id, f2_id, [{"column_name": "account_id"}]
            )
            assert any(c["column"] == "account_id" for c in candidates)

            profs = db.scalars(
                select(TableProfile).where(
                    TableProfile.tenant_id == tenant_id, TableProfile.file_id == file_id
                )
            ).all()
            schema_dicts = [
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

        pq_path = tmp_path / "cryptic.parquet"
        pq.write_table(pa.table({"account_id": ["a1", "a2"], "c_17": [420, 580]}), pq_path)
        llm = _DictionaryAwareLLM()
        ctx = RunContext(
            tenant_id=tenant_id,
            user_id=uuid.uuid4(),
            user_email=email,
            user_role="Owner",
            thread_id=uuid.uuid4(),
            run_id=uuid.uuid4(),
            local_tables={"cryptic": pq_path},
        )
        out = asyncio.run(
            AnalystAgent(llm=llm).run(
                ctx,
                {
                    "question": "What is total Monthly recurring revenue?",
                    "schemas": {"cryptic": schema_dicts},
                },
            )
        )
        assert out.data["results"]["m1"].scalars["total_mrr"] == 1000
    finally:
        with SessionLocal() as db:
            db.execute(text("DELETE FROM tenants WHERE id = :tid"), {"tid": tenant_id})
            db.commit()
