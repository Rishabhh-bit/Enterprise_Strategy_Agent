import uuid

from esa.config import get_settings
from esa.db import SessionLocal, set_tenant_context, verify_non_superuser_db_role
from esa.ingest.tabular import ingest_tabular_file
from esa.main import app
from esa.models import Message, Result, Run, Thread, Watch
from esa.storage import ensure_bucket, get_s3_client
from fastapi.testclient import TestClient
from sqlalchemy import select, text


def test_db_role_and_rls_enforced_on_all_tenant_tables() -> None:
    verify_non_superuser_db_role()
    tables = (
        "files",
        "threads",
        "messages",
        "chunks",
        "results",
        "runs",
        "watches",
        "exports",
        "users",
        "audit_log",
        "table_profiles",
        "run_steps",
    )
    with SessionLocal() as db:
        rows = db.execute(
            text(
                "SELECT relname, relrowsecurity, relforcerowsecurity "
                "FROM pg_class WHERE relname = ANY(:tables) ORDER BY relname"
            ),
            {"tables": list(tables)},
        ).all()
    assert len(rows) == len(tables)
    for relname, rls, force_rls in rows:
        assert rls is True, f"{relname} missing relrowsecurity"
        assert force_rls is True, f"{relname} missing relforcerowsecurity"


def test_openapi_tenant_sweep_isolation() -> None:
    email_a = f"sweep-a-{uuid.uuid4()}@acme.test"
    email_b = f"sweep-b-{uuid.uuid4()}@acme.test"
    client_a = TestClient(app, base_url="https://testserver")
    client_b = TestClient(app, base_url="https://testserver")

    la = client_a.post("/auth/signup", json={"email": email_a, "password": "secret-password"})
    assert la.status_code == 200
    tenant_a = uuid.UUID(la.json()["tenant_id"])
    user_a = uuid.UUID(la.json()["id"])

    lb = client_b.post("/auth/signup", json={"email": email_b, "password": "secret-password"})
    assert lb.status_code == 200

    # Seed Tenant A with file, table_profile, thread, message, run, result, watch
    csv_bytes = b"id,segment,mrr\na1,Enterprise,1200\n"
    up = client_a.post(
        "/files/upload-url",
        json={"name": "sweep.csv", "mime": "text/csv", "bytes": len(csv_bytes)},
    )
    assert up.status_code == 200
    file_id = up.json()["file_id"]
    settings = get_settings()
    ensure_bucket()
    get_s3_client().put_object(
        Bucket=settings.s3_bucket,
        Key=f"{tenant_a}/uploads/{file_id}/sweep.csv",
        Body=csv_bytes,
    )
    ingest_tabular_file(uuid.UUID(file_id), tenant_a)

    thread_resp = client_a.post("/threads", json={"title": "Tenant A Secret Thread"})
    assert thread_resp.status_code == 201
    thread_id = thread_resp.json()["id"]

    msg_id = str(uuid.uuid4())
    run_id = str(uuid.uuid4())
    result_id = str(uuid.uuid4())
    watch_id = str(uuid.uuid4())
    export_id = str(uuid.uuid4())

    with SessionLocal() as db:
        set_tenant_context(db, tenant_a)
        t_obj = db.scalars(select(Thread).where(Thread.id == uuid.UUID(thread_id))).first()
        assert t_obj is not None
        db.add(
            Message(
                id=uuid.UUID(msg_id),
                tenant_id=tenant_a,
                thread_id=t_obj.id,
                role="assistant",
                blocks=[{"type": "answer", "text": "Secret A", "cites": []}],
                citations={},
            )
        )
        db.flush()
        db.add(
            Run(
                id=uuid.UUID(run_id),
                tenant_id=tenant_a,
                message_id=uuid.UUID(msg_id),
                route={},
                status="done",
            )
        )
        db.flush()
        db.add(
            Result(
                id=uuid.UUID(result_id),
                tenant_id=tenant_a,
                run_id=uuid.UUID(run_id),
                sql="SELECT 1",
                row_count=1,
                preview=[{"x": 1}],
            )
        )
        db.add(
            Watch(
                id=uuid.UUID(watch_id),
                tenant_id=tenant_a,
                user_id=user_a,
                question="Secret Watch A",
                schedule="0 9 * * 1",
                threshold={},
                active=True,
            )
        )
        db.commit()

    # Sweep every route in OpenAPI as Tenant B targeting Tenant A IDs
    schema = app.openapi()
    skip_prefixes = ("/auth/", "/healthz", "/metrics", "/me", "/workspace/delete", "/stripe/")
    a_ids = {file_id, thread_id, msg_id, run_id, result_id, watch_id, export_id, str(tenant_a)}

    swept = 0
    for path, methods in schema["paths"].items():
        if path.startswith(skip_prefixes):
            continue
        concrete_path = path
        if "{thread_id}" in concrete_path:
            concrete_path = concrete_path.replace("{thread_id}", thread_id)
        if "{file_id}" in concrete_path:
            concrete_path = concrete_path.replace("{file_id}", file_id)
        if "{run_id}" in concrete_path:
            concrete_path = concrete_path.replace("{run_id}", run_id)
        if "{result_id}" in concrete_path:
            concrete_path = concrete_path.replace("{result_id}", result_id)
        if "{message_id}" in concrete_path:
            concrete_path = concrete_path.replace("{message_id}", msg_id)
        if "{export_id}" in concrete_path:
            concrete_path = concrete_path.replace("{export_id}", export_id)
        if "{watch_id}" in concrete_path:
            concrete_path = concrete_path.replace("{watch_id}", watch_id)
        if "{citation_id}" in concrete_path:
            concrete_path = concrete_path.replace("{citation_id}", "c1")
        if "{id}" in concrete_path:
            concrete_path = concrete_path.replace("{id}", thread_id)
        if "{target_user_id}" in concrete_path:
            concrete_path = concrete_path.replace("{target_user_id}", str(user_a))
        if "{user_id}" in concrete_path:
            concrete_path = concrete_path.replace("{user_id}", str(user_a))

        for method in methods:
            if method.lower() not in {"get", "post", "patch", "delete"}:
                continue
            swept += 1
            if "{" in concrete_path:
                continue
            resp = client_b.request(method.upper(), concrete_path)
            if resp.status_code in (403, 404, 422, 400, 503):
                continue
            assert (
                resp.status_code == 200
            ), f"{method.upper()} {concrete_path} -> {resp.status_code}"
            body = resp.text
            for aid in a_ids:
                assert (
                    aid not in body
                ), f"Tenant A ID {aid} leaked on {method.upper()} {concrete_path}"
            assert "Tenant A Secret Thread" not in body
            assert "Secret Watch A" not in body
            assert "sweep.csv" not in body

    assert swept >= 15
