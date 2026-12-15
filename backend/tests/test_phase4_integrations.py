"""Phase 4 tests for ATS and Calendar integration connectors and webhooks."""

import hashlib
import hmac
import json

from fastapi.testclient import TestClient


def test_greenhouse_webhook_signature_and_stage_change(client: TestClient) -> None:
    cand = client.post(
        "/api/v1/candidates",
        json={"external_id": "gh-cand-1", "full_name": "Elena Candidate"},
    ).json()
    req = client.post(
        "/api/v1/requisitions",
        json={"external_id": "gh-job-1", "title": "Backend Engineer"},
    ).json()
    app_record = client.post(
        "/api/v1/applications",
        json={
            "external_id": "gh-app-1",
            "candidate_id": cand["id"],
            "requisition_id": req["id"],
        },
    ).json()

    secret = "gh-super-secret"
    cfg = client.post(
        "/api/v1/integrations/configs",
        json={
            "provider": "greenhouse",
            "name": "Greenhouse Prod",
            "webhook_secret": secret,
        },
    )
    assert cfg.status_code == 201
    assert cfg.json()["has_webhook_secret"] is True

    body = json.dumps(
        {
            "event_id": "gh-evt-100",
            "action": "candidate_stage_change",
            "payload": {
                "application": {
                    "id": "gh-app-1",
                    "candidate": {"id": "gh-cand-1"},
                    "jobs": [{"id": "gh-job-1"}],
                    "current_stage": {"name": "Technical Interview"},
                }
            },
        }
    ).encode("utf-8")

    # Invalid signature -> 401
    bad = client.post(
        "/api/v1/integrations/greenhouse/webhook",
        content=body,
        headers={"Signature": "sha256 deadbeef", "Content-Type": "application/json"},
    )
    assert bad.status_code == 401

    # Valid signature -> 200 and updates application stage
    sig = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    good = client.post(
        "/api/v1/integrations/greenhouse/webhook",
        content=body,
        headers={"Signature": f"sha256 {sig}", "Content-Type": "application/json"},
    )
    assert good.status_code == 200
    assert good.json()["events_created"] == 1

    # Duplicate replay -> events_duplicate == 1
    replay = client.post(
        "/api/v1/integrations/greenhouse/webhook",
        content=body,
        headers={"Signature": f"sha256 {sig}", "Content-Type": "application/json"},
    )
    assert replay.status_code == 200
    assert replay.json()["events_duplicate"] == 1

    updated_app = client.get(f"/api/v1/applications/{app_record['id']}").json()
    assert updated_app["current_stage"] == "Technical Interview"


def test_google_calendar_and_outlook_webhooks(client: TestClient) -> None:
    cand = client.post(
        "/api/v1/candidates",
        json={"external_id": "cal-cand-1", "full_name": "Cal Candidate"},
    ).json()
    req = client.post(
        "/api/v1/requisitions",
        json={"external_id": "cal-job-1", "title": "SRE"},
    ).json()
    app_record = client.post(
        "/api/v1/applications",
        json={
            "external_id": "cal-app-1",
            "candidate_id": cand["id"],
            "requisition_id": req["id"],
        },
    ).json()

    # Google Calendar setup + sync + exists
    gcal_token = "gcal-channel-secret"
    client.post(
        "/api/v1/integrations/configs",
        json={
            "provider": "google_calendar",
            "name": "Google Calendar",
            "webhook_secret": gcal_token,
        },
    )

    sync_resp = client.post(
        "/api/v1/integrations/google_calendar/webhook",
        json={},
        headers={
            "X-Goog-Channel-Token": gcal_token,
            "X-Goog-Resource-State": "sync",
        },
    )
    assert sync_resp.status_code == 200
    assert sync_resp.json()["events_received"] == 0

    gcal_resp = client.post(
        "/api/v1/integrations/google_calendar/webhook",
        json={
            "id": "gcal-int-1",
            "status": "confirmed",
            "application_external_id": "cal-app-1",
            "start": "2026-12-20T15:00:00Z",
            "end": "2026-12-20T16:00:00Z",
        },
        headers={
            "X-Goog-Channel-Token": gcal_token,
            "X-Goog-Resource-State": "exists",
        },
    )
    assert gcal_resp.status_code == 200
    assert gcal_resp.json()["events_created"] == 1

    # Verify attendance remains unverified (never inferred from calendar)
    interviews = client.get(f"/api/v1/interviews?application_id={app_record['id']}").json()
    assert len(interviews) == 1
    assert interviews[0]["attendance_status"] == "unverified"

    # Microsoft Outlook validation handshake + notification
    outlook_secret = "outlook-client-state"
    client.post(
        "/api/v1/integrations/configs",
        json={
            "provider": "microsoft_outlook",
            "name": "Outlook Calendar",
            "webhook_secret": outlook_secret,
        },
    )

    handshake = client.post(
        "/api/v1/integrations/microsoft_outlook/webhook?validationToken=abc-123"
    )
    assert handshake.status_code == 200
    assert handshake.text == "abc-123"

    outlook_resp = client.post(
        "/api/v1/integrations/microsoft_outlook/webhook",
        json={
            "value": [
                {
                    "clientState": outlook_secret,
                    "changeType": "created",
                    "resourceData": {
                        "id": "ms-int-1",
                        "application_external_id": "cal-app-1",
                    },
                }
            ]
        },
    )
    assert outlook_resp.status_code == 200
    assert outlook_resp.json()["events_created"] == 1
