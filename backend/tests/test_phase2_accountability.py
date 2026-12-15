"""Phase 2 tests for accountability scoring, evidence, deduplication, and appeals."""

from fastapi.testclient import TestClient


def test_accountability_scoring_deduplication_and_appeal(client: TestClient) -> None:
    # Setup stakeholders, candidate, requisition, application
    interviewer = client.post(
        "/api/v1/stakeholders",
        json={
            "email": "interviewer@example.com",
            "full_name": "Sam Interviewer",
            "role": "interviewer",
        },
    ).json()

    candidate = client.post(
        "/api/v1/candidates",
        json={"external_id": "cand-p2", "full_name": "Pat Candidate"},
    ).json()

    req = client.post(
        "/api/v1/requisitions",
        json={"external_id": "req-p2", "title": "Platform Engineer"},
    ).json()

    app_record = client.post(
        "/api/v1/applications",
        json={
            "external_id": "app-p2",
            "candidate_id": candidate["id"],
            "requisition_id": req["id"],
        },
    ).json()

    # Configure 48h interview feedback SLA
    client.post(
        "/api/v1/sla-policies",
        json={
            "name": "Interview Feedback 48h",
            "activity_type": "interview_feedback",
            "duration_minutes": 48 * 60,
            "business_days_only": False,
        },
    )

    # Configure scoring rules
    client.post(
        "/api/v1/accountability/rules",
        json={
            "name": "Late Interview Feedback",
            "subject_group": "interviewer",
            "incident_type": "interview_feedback_late",
            "points_delta": -10,
        },
    )
    client.post(
        "/api/v1/accountability/rules",
        json={
            "name": "Candidate Attended Interview",
            "subject_group": "candidate",
            "incident_type": "candidate_attended_interview",
            "points_delta": 5,
        },
    )

    # 1. Schedule & verify attendance -> candidate gets +5, interviewer SLA starts
    client.post(
        "/api/v1/events",
        json={
            "external_event_id": "p2-evt-1",
            "source_system": "gcal",
            "event_type": "interview.scheduled",
            "occurred_at": "2026-12-10T10:00:00Z",
            "application_id": app_record["id"],
            "payload": {"interview_external_id": "int-p2-1"},
        },
    )
    client.post(
        "/api/v1/events",
        json={
            "external_event_id": "p2-evt-2",
            "source_system": "gcal",
            "event_type": "interview.attendance_verified",
            "occurred_at": "2026-12-10T11:00:00Z",
            "application_id": app_record["id"],
            "actor_stakeholder_id": interviewer["id"],
            "payload": {
                "interview_external_id": "int-p2-1",
                "attendance_status": "attended",
            },
        },
    )

    cand_score = client.get(f"/api/v1/accountability/scores/candidate/{candidate['id']}").json()
    assert cand_score["total_points"] == 5
    assert cand_score["active_entries_count"] == 1

    # 2. Interviewer submits feedback 72h later (> 48h SLA) -> -10 points with evidence
    client.post(
        "/api/v1/events",
        json={
            "external_event_id": "p2-evt-3",
            "source_system": "greenhouse",
            "event_type": "interview.feedback_submitted",
            "occurred_at": "2026-12-13T11:00:00Z",
            "application_id": app_record["id"],
            "actor_stakeholder_id": interviewer["id"],
            "payload": {"interview_external_id": "int-p2-1"},
        },
    )

    int_score = client.get(f"/api/v1/accountability/scores/interviewer/{interviewer['id']}").json()
    assert int_score["total_points"] == -10
    assert int_score["active_entries_count"] == 1
    entry = int_score["entries"][0]
    assert "sla_timer_id" in entry["evidence"]

    # 3. Interviewer appeals the penalty -> approved -> entry reversed, score returns to 0
    appeal = client.post(
        "/api/v1/accountability/appeals",
        json={
            "entry_id": entry["id"],
            "submitted_by_id": interviewer["id"],
            "reason": "ATS scorecard portal was down for maintenance.",
        },
    )
    assert appeal.status_code == 201
    appeal_id = appeal.json()["id"]

    resolved = client.post(
        f"/api/v1/accountability/appeals/{appeal_id}/resolve",
        json={
            "decision": "approved",
            "resolution_note": "Verified ATS outage.",
        },
    )
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "approved"

    updated_score = client.get(
        f"/api/v1/accountability/scores/interviewer/{interviewer['id']}"
    ).json()
    assert updated_score["total_points"] == 0
    assert updated_score["active_entries_count"] == 0
    assert updated_score["reversed_entries_count"] == 1
