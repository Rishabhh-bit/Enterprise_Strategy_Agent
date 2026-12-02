from esa.main import app
from esa.plans import PLANS
from fastapi.testclient import TestClient


def test_get_plans_serves_single_source_of_truth() -> None:
    with TestClient(app, base_url="https://testserver") as client:
        resp = client.get("/plans")
        assert resp.status_code == 200
        data = resp.json()
        assert [p["id"] for p in data] == ["free", "pro", "enterprise"]
        for item in data:
            spec = PLANS[item["id"]]
            assert item["price_monthly_usd"] == spec.price_monthly_usd
            assert item["limits"]["max_files"] == spec.limits.max_files
            assert item["features"]["watches"] == spec.features.watches
