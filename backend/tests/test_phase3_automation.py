"""Phase 3 tests for SLA breach sweeps, neutral notifications, and delivery tracking."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.sla.service import sweep_sla_timers


def test_sla_breach_sweep_notifications_and_delivery_lifecycle(client: TestClient) -> None:
    recruiter = client.post(
        "/api/v1/stakeholders",
        json={
            "email": "recruiter-p3@example.com",
            "full_name": "Taylor Recruiter",
            "role": "recruiter",
        },
    ).json()

    candidate = client.post(
        "/api/v1/candidates",
        json={
            "external_id": "cand-p3",
            "email": "candidate-p3@example.com",
            "full_name": "Jordan Candidate",
        },
    ).json()

    req = client.post(
        "/api/v1/requisitions",
        json={
            "external_id": "req-p3",
            "title": "Staff Infrastructure Engineer",
            "recruiter_id": recruiter["id"],
        },
    ).json()

    app_record = client.post(
        "/api/v1/applications",
        json={
            "external_id": "app-p3",
            "candidate_id": candidate["id"],
            "requisition_id": req["id"],
            "owner_stakeholder_id": recruiter["id"],
        },
    ).json()

    client.post(
        "/api/v1/sla-policies",
        json={
            "name": "Status Update 7d",
            "activity_type": "candidate_status_update",
            "duration_minutes": 7 * 1440,
            "business_days_only": True,
        },
    )

    client.post(
        "/api/v1/accountability/rules",
        json={
            "name": "Overdue Status Update",
            "subject_group": "recruiter",
            "incident_type": "status_update_overdue",
            "points_delta": -10,
        },
    )

    # Event occurred 20 days ago -> SLA is already overdue
    old_date = (datetime.now(UTC) - timedelta(days=20)).isoformat()
    client.post(
        "/api/v1/events",
        json={
            "external_event_id": "p3-evt-1",
            "source_system": "lever",
            "event_type": "candidate.applied",
            "occurred_at": old_date,
            "candidate_id": candidate["id"],
            "requisition_id": req["id"],
            "application_id": app_record["id"],
        },
    )

    # Trigger SLA sweep
    sweep_resp = client.post("/api/v1/sla-timers/sweep")
    assert sweep_resp.status_code == 200
    sweep_data = sweep_resp.json()
    assert sweep_data["breached_count"] == 1
    assert sweep_data["notifications_attempted"] == 2

    # Verify recruiter penalty was recorded
    score = client.get(f"/api/v1/accountability/scores/recruiter/{recruiter['id']}").json()
    assert score["total_points"] == -10

    # Verify notifications: 1 escalation to recruiter, 1 neutral update to candidate
    notifs = client.get("/api/v1/notifications").json()
    assert len(notifs) == 2
    by_template = {n["template_key"]: n for n in notifs}
    assert "sla_breach_escalation" in by_template
    assert "neutral_delay_update" in by_template

    cand_notif = by_template["neutral_delay_update"]
    assert "rejected" not in cand_notif["body"].lower()
    assert "selected" not in cand_notif["body"].lower()
    assert cand_notif["status"] == "attempted"
    assert cand_notif["delivered_at"] is None
    assert cand_notif["replied_at"] is None

    # Verify separate delivered and replied tracking
    delivered = client.post(f"/api/v1/notifications/{cand_notif['id']}/mark-delivered").json()
    assert delivered["status"] == "delivered"
    assert delivered["delivered_at"] is not None
    assert delivered["replied_at"] is None

    replied = client.post(f"/api/v1/notifications/{cand_notif['id']}/mark-replied").json()
    assert replied["status"] == "replied"
    assert replied["replied_at"] is not None


def test_upcoming_reminder_sent_once(client: TestClient, db_session: Session) -> None:
    recruiter = client.post(
        "/api/v1/stakeholders",
        json={
            "email": "reminder-recruiter@example.com",
            "full_name": "Casey Recruiter",
            "role": "recruiter",
        },
    ).json()
    cand = client.post(
        "/api/v1/candidates",
        json={"external_id": "cand-rem", "full_name": "Morgan"},
    ).json()
    req = client.post(
        "/api/v1/requisitions",
        json={"external_id": "req-rem", "title": "QA Engineer"},
    ).json()
    app_record = client.post(
        "/api/v1/applications",
        json={
            "external_id": "app-rem",
            "candidate_id": cand["id"],
            "requisition_id": req["id"],
            "owner_stakeholder_id": recruiter["id"],
        },
    ).json()
    client.post(
        "/api/v1/sla-policies",
        json={
            "name": "Quick Update 1h",
            "activity_type": "candidate_status_update",
            "duration_minutes": 60,
            "business_days_only": False,
        },
    )

    now = datetime.now(UTC)
    client.post(
        "/api/v1/events",
        json={
            "external_event_id": "rem-evt-1",
            "source_system": "manual",
            "event_type": "candidate.applied",
            "occurred_at": now.isoformat(),
            "application_id": app_record["id"],
        },
    )

    # Sweep with 120-minute reminder window -> sends 1 reminder
    first = sweep_sla_timers(
        db_session,
        now=now + timedelta(minutes=10),
        reminder_window_minutes=120,
    )
    db_session.commit()
    assert first["reminded_count"] == 1
    assert first["notifications_attempted"] == 1

    # Second sweep -> does NOT resend reminder
    second = sweep_sla_timers(
        db_session, now=now + timedelta(minutes=20), reminder_window_minutes=120
    )
    assert second["reminded_count"] == 0
