"""Tests for holiday calendar CRUD and SLA deadline holiday skipping."""

from fastapi.testclient import TestClient


def test_holiday_calendar_crud_and_sla_skipping(client: TestClient) -> None:
    # Add a holiday on Thursday 2026-12-24
    h = client.post(
        "/api/v1/holidays",
        json={
            "holiday_date": "2026-12-24",
            "name": "Company Holiday",
            "region": "global",
        },
    )
    assert h.status_code == 201
    holiday_id = h.json()["id"]

    # Duplicate date returns 409
    dup = client.post(
        "/api/v1/holidays",
        json={"holiday_date": "2026-12-24", "name": "Duplicate"},
    )
    assert dup.status_code == 409

    assert len(client.get("/api/v1/holidays").json()) == 1

    # Configure a 1-business-day SLA policy
    client.post(
        "/api/v1/sla-policies",
        json={
            "name": "1 Business Day Update",
            "activity_type": "candidate_status_update",
            "duration_minutes": 1440,
            "business_days_only": True,
        },
    )

    cand = client.post(
        "/api/v1/candidates",
        json={"external_id": "hol-cand-1", "full_name": "Holiday Candidate"},
    ).json()
    req = client.post(
        "/api/v1/requisitions",
        json={"external_id": "hol-req-1", "title": "Engineer"},
    ).json()
    app_record = client.post(
        "/api/v1/applications",
        json={
            "external_id": "hol-app-1",
            "candidate_id": cand["id"],
            "requisition_id": req["id"],
        },
    ).json()

    # Applied Wed 2026-12-23 10:00 UTC -> skips Thu 2026-12-24 (holiday) -> Fri 2026-12-25 10:00 UTC
    client.post(
        "/api/v1/events",
        json={
            "external_event_id": "hol-evt-1",
            "source_system": "manual",
            "event_type": "candidate.applied",
            "occurred_at": "2026-12-23T10:00:00Z",
            "application_id": app_record["id"],
        },
    )

    timers = client.get("/api/v1/sla-timers").json()
    assert len(timers) == 1
    assert timers[0]["due_at"].startswith("2026-12-25T10:00:00")

    # Delete holiday
    del_resp = client.delete(f"/api/v1/holidays/{holiday_id}")
    assert del_resp.status_code == 204
    assert client.get("/api/v1/holidays").json() == []
