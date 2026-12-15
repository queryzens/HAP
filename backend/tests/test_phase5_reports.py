"""Phase 5 backend tests for overview reporting endpoint."""

from fastapi.testclient import TestClient


def test_overview_report_endpoint(client: TestClient) -> None:
    resp = client.get("/api/v1/reports/overview")
    assert resp.status_code == 200
    data = resp.json()
    assert data["sla_compliance_rate"] == 100.0
    assert data["active_requisitions"] == 0
    assert data["requisition_bottlenecks"] == []
