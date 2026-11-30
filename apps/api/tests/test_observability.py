from esa.main import app
from fastapi.testclient import TestClient


def test_metrics_and_request_id_header() -> None:
    client = TestClient(app)
    h = client.get("/healthz")
    assert h.status_code == 200
    assert "x-request-id" in h.headers

    m = client.get("/metrics")
    assert m.status_code == 200
    assert "esa_http_requests_total" in m.text
    assert "esa_http_request_duration_ms_count" in m.text
