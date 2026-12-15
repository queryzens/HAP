"""Phase 1 MVP integration tests covering events, SLA timers, and audit logging."""

from datetime import UTC, datetime

from fastapi.testclient import TestClient

from app.modules.sla.service import calculate_due_at


def test_health_endpoint(client: TestClient) -> None:
    root_resp = client.get("/")
    assert root_resp.status_code == 200
    assert root_resp.json()["docs"] == "/docs"

    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_business_day_sla_skips_weekend() -> None:
    # Friday 2026-12-18 12:00 UTC + 1 business day (1440 mins) -> Monday 2026-12-21 12:00 UTC
    friday = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
    due = calculate_due_at(friday, 1440, business_days_only=True)
    assert due == datetime(2026, 12, 21, 12, 0, tzinfo=UTC)


def test_end_to_end_event_ingestion_sla_and_audit(client: TestClient) -> None:
    # 1. Register recruiter, candidate, requisition, and application
    recruiter = client.post(
        "/api/v1/stakeholders",
        json={
            "email": "recruiter@example.com",
            "full_name": "Alex Recruiter",
            "role": "recruiter",
        },
    ).json()

    candidate = client.post(
        "/api/v1/candidates",
        json={
            "external_id": "cand-101",
            "email": "jane@example.com",
            "full_name": "Jane Doe",
        },
    ).json()

    requisition = client.post(
        "/api/v1/requisitions",
        json={
            "external_id": "req-202",
            "title": "Senior Backend Engineer",
            "recruiter_id": recruiter["id"],
        },
    ).json()

    application = client.post(
        "/api/v1/applications",
        json={
            "external_id": "app-303",
            "candidate_id": candidate["id"],
            "requisition_id": requisition["id"],
            "owner_stakeholder_id": recruiter["id"],
        },
    ).json()

    # 2. Configure SLA policies
    client.post(
        "/api/v1/sla-policies",
        json={
            "name": "Candidate Status Update (7 business days)",
            "activity_type": "candidate_status_update",
            "duration_minutes": 7 * 1440,
            "business_days_only": True,
        },
    )
    client.post(
        "/api/v1/sla-policies",
        json={
            "name": "Interview Feedback (48 hours)",
            "activity_type": "interview_feedback",
            "duration_minutes": 48 * 60,
            "business_days_only": False,
        },
    )

    # 3. Ingest candidate.applied event
    applied_payload = {
        "external_event_id": "evt-1",
        "source_system": "greenhouse",
        "event_type": "candidate.applied",
        "occurred_at": "2026-12-16T10:00:00Z",
        "candidate_id": candidate["id"],
        "requisition_id": requisition["id"],
        "application_id": application["id"],
    }
    r1 = client.post("/api/v1/events", json=applied_payload)
    assert r1.status_code == 201
    assert r1.json()["duplicate"] is False

    # 4. Idempotent replay returns 200 and does not duplicate SLA timers
    r2 = client.post("/api/v1/events", json=applied_payload)
    assert r2.status_code == 200
    assert r2.json()["duplicate"] is True

    timers = client.get("/api/v1/sla-timers").json()
    assert len(timers) == 1
    assert timers[0]["status"] == "active"

    # 5. Pause and resume the SLA timer
    timer_id = timers[0]["id"]
    paused = client.post(f"/api/v1/sla-timers/{timer_id}/pause")
    assert paused.status_code == 200
    assert paused.json()["status"] == "paused"

    resumed = client.post(f"/api/v1/sla-timers/{timer_id}/resume")
    assert resumed.status_code == 200
    assert resumed.json()["status"] == "active"

    # 6. Schedule interview, verify attendance, and submit feedback
    sched_resp = client.post(
        "/api/v1/events",
        json={
            "external_event_id": "evt-2",
            "source_system": "greenhouse",
            "event_type": "interview.scheduled",
            "occurred_at": "2026-12-16T11:00:00Z",
            "application_id": application["id"],
            "payload": {"interview_external_id": "int-900"},
        },
    )
    assert sched_resp.status_code == 201

    attend_resp = client.post(
        "/api/v1/events",
        json={
            "external_event_id": "evt-3",
            "source_system": "greenhouse",
            "event_type": "interview.attendance_verified",
            "occurred_at": "2026-12-16T13:00:00Z",
            "application_id": application["id"],
            "payload": {
                "interview_external_id": "int-900",
                "attendance_status": "attended",
            },
        },
    )
    assert attend_resp.status_code == 201

    feedback_resp = client.post(
        "/api/v1/events",
        json={
            "external_event_id": "evt-4",
            "source_system": "greenhouse",
            "event_type": "interview.feedback_submitted",
            "occurred_at": "2026-12-16T14:00:00Z",
            "application_id": application["id"],
            "payload": {"interview_external_id": "int-900"},
        },
    )
    assert feedback_resp.status_code == 201

    # Verify audit log hash chain
    logs = client.get("/api/v1/audit-logs?limit=50").json()
    assert len(logs) >= 5
    # logs are returned newest-first; verify chain links backward
    for i in range(len(logs) - 1):
        assert logs[i]["previous_hash"] == logs[i + 1]["entry_hash"]
