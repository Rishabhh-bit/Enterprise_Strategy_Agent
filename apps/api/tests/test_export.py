import io
import uuid

import pptx
from esa.db import SessionLocal, set_tenant_context
from esa.main import app
from esa.models import Message, Thread
from fastapi.testclient import TestClient
from pypdf import PdfReader
from sqlalchemy import text


def test_brief_export_pdf_and_pptx() -> None:
    email = f"export-{uuid.uuid4()}@acme.test"
    client = TestClient(app, base_url="https://testserver")
    login = client.post("/auth/signup", json={"email": email, "password": "secret-password"})
    assert login.status_code == 200
    tenant_id = uuid.UUID(login.json()["tenant_id"])
    user_id = uuid.UUID(login.json()["id"])

    thread_id = uuid.uuid4()
    msg_id = uuid.uuid4()

    with SessionLocal() as db:
        set_tenant_context(db, tenant_id)
        db.execute(text("UPDATE tenants SET plan = 'pro' WHERE id = :tid"), {"tid": tenant_id})
        db.add(Thread(id=thread_id, tenant_id=tenant_id, user_id=user_id, title="Export Test"))
        db.flush()
        db.add(
            Message(
                id=msg_id,
                tenant_id=tenant_id,
                thread_id=thread_id,
                role="assistant",
                blocks=[
                    {"type": "answer", "text": "Churn is 5.0% [c1].", "cites": ["c1"]},
                    {
                        "type": "exhibit",
                        "kind": "bar",
                        "result_id": "r1",
                        "encoding": {"x": "segment", "y": "churn_pct"},
                        "caption": "Exhibit 1. Churn by segment.",
                    },
                    {
                        "type": "brief",
                        "decision": "Select Q4 retention plan.",
                        "options": [
                            {
                                "name": "CSM Outreach",
                                "effect": "-0.8pp",
                                "cost": "$45,000",
                                "time_to_impact": "30 days",
                            },
                            {
                                "name": "Discount",
                                "effect": "-1.1pp",
                                "cost": "$120,000",
                                "time_to_impact": "60 days",
                            },
                        ],
                        "recommendation": "CSM Outreach",
                        "reasoning": ["Faster payback."],
                        "risks": ["CSM capacity."],
                        "flips_if": ["Churn > 6%."],
                        "next_30_days": ["Assign 38 accounts."],
                    },
                    {"type": "caveats", "items": ["Excludes trials."]},
                    {"type": "trace", "steps": [], "total_ms": 100, "cost_usd": 0.0},
                ],
                citations={
                    "c1": {
                        "id": "c1",
                        "kind": "query",
                        "result_id": "r1",
                        "sql": "SELECT 5.0 AS churn_pct",
                        "row_count": 1,
                    }
                },
            )
        )
        db.commit()

    try:
        # Export PDF
        pdf_res = client.post(f"/briefs/{msg_id}/export?format=pdf")
        assert pdf_res.status_code == 200
        pdf_id = pdf_res.json()["export_id"]
        pdf_dl = client.get(f"/exports/{pdf_id}")
        assert pdf_dl.status_code == 200
        reader = PdfReader(io.BytesIO(pdf_dl.content))
        pdf_text = "\n".join(p.extract_text() or "" for p in reader.pages)
        assert "Select Q4 retention plan" in pdf_text
        assert "SELECT 5.0 AS churn_pct" in pdf_text

        # Export PPTX
        pptx_res = client.post(f"/briefs/{msg_id}/export?format=pptx")
        assert pptx_res.status_code == 200
        pptx_id = pptx_res.json()["export_id"]
        pptx_dl = client.get(f"/exports/{pptx_id}")
        assert pptx_dl.status_code == 200
        prs = pptx.Presentation(io.BytesIO(pptx_dl.content))
        assert len(prs.slides) == 3
        slide_texts = [
            shape.text
            for slide in prs.slides
            for shape in slide.shapes
            if shape.has_text_frame
        ]
        joined = "\n".join(slide_texts)
        assert "Select Q4 retention plan" in joined
        assert "SELECT 5.0 AS churn_pct" in joined
    finally:
        with SessionLocal() as db:
            db.execute(text("DELETE FROM tenants WHERE id = :tid"), {"tid": tenant_id})
            db.commit()
