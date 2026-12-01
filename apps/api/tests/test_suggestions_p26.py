import uuid

from esa.config import get_settings
from esa.ingest.tabular import ingest_tabular_file
from esa.main import app
from esa.storage import ensure_bucket, get_s3_client
from fastapi.testclient import TestClient


def test_generated_suggestions_reflect_unrelated_dataset_columns() -> None:
    email = f"p26-sug-{uuid.uuid4().hex[:8]}@acme.test"
    with TestClient(app, base_url="https://testserver") as client:
        signup = client.post(
            "/auth/signup",
            json={"email": email, "password": "StrongPassword123!", "tenant_name": "Hospital Org"},
        )
        assert signup.status_code == 200, signup.text
        tenant_id = uuid.UUID(signup.json()["tenant_id"])

        csv_bytes = (
            b"ward_name,length_of_stay_days,admission_cost\n"
            b"Cardiology,4,3200\n"
            b"Neurology,6,4800\n"
            b"Cardiology,2,1900\n"
        )
        up = client.post(
            "/files/upload-url",
            json={"name": "hospital_admissions.csv", "mime": "text/csv", "bytes": len(csv_bytes)},
        )
        assert up.status_code == 200, up.text
        file_id = uuid.UUID(up.json()["file_id"])
        key = up.json()["fields"]["key"]

        settings = get_settings()
        ensure_bucket()
        get_s3_client().put_object(Bucket=settings.s3_bucket, Key=key, Body=csv_bytes)

        ingest_tabular_file(file_id, tenant_id)

        resp = client.get("/threads/suggestions")
        assert resp.status_code == 200, resp.text
        suggestions: list[str] = resp.json()["suggestions"]
        assert len(suggestions) == 3
        joined = " ".join(suggestions).lower()
        assert "churn" not in joined
        assert "mrr" not in joined
        assert any(
            col in joined
            for col in ("ward_name", "length_of_stay_days", "admission_cost", "hospital_admissions")
        )
