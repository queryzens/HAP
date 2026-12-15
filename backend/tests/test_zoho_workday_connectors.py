"""Tests for Zoho Recruit and Workday Recruiting webhook connectors."""

import hashlib
import hmac
import json

from fastapi.testclient import TestClient


def test_zoho_recruit_webhook_connector(client: TestClient) -> None:
    cand = client.post(
        "/api/v1/candidates",
        json={"external_id": "zoho-cand-1", "full_name": "Aarav Candidate"},
    ).json()
    req = client.post(
        "/api/v1/requisitions",
        json={"external_id": "zoho-job-1", "title": "Full-Stack Engineer"},
    ).json()
    app_record = client.post(
        "/api/v1/applications",
        json={
            "external_id": "zoho-app-1",
            "candidate_id": cand["id"],
            "requisition_id": req["id"],
        },
    ).json()

    secret = "zoho-webhook-secret"
    cfg = client.post(
        "/api/v1/integrations/configs",
        json={
            "provider": "zoho_recruit",
            "name": "Zoho Recruit India",
            "webhook_secret": secret,
        },
    )
    assert cfg.status_code == 201

    payload = {
        "event_id": "zoho-evt-1",
        "event_type": "stage_changed",
        "application_id": "zoho-app-1",
        "candidate_id": "zoho-cand-1",
        "job_opening_id": "zoho-job-1",
        "stage": "Manager Round",
    }

    bad = client.post(
        "/api/v1/integrations/zoho_recruit/webhook",
        json=payload,
        headers={"X-Zoho-Webhook-Token": "wrong"},
    )
    assert bad.status_code == 401

    good = client.post(
        "/api/v1/integrations/zoho_recruit/webhook",
        json=payload,
        headers={"X-Zoho-Webhook-Token": secret},
    )
    assert good.status_code == 200
    assert good.json()["events_created"] == 1

    updated = client.get(f"/api/v1/applications/{app_record['id']}").json()
    assert updated["current_stage"] == "Manager Round"


def test_workday_webhook_connector(client: TestClient) -> None:
    cand = client.post(
        "/api/v1/candidates",
        json={"external_id": "wd-cand-1", "full_name": "Priya Candidate"},
    ).json()
    req = client.post(
        "/api/v1/requisitions",
        json={"external_id": "wd-req-1", "title": "Data Engineer"},
    ).json()
    app_record = client.post(
        "/api/v1/applications",
        json={
            "external_id": "wd-app-1",
            "candidate_id": cand["id"],
            "requisition_id": req["id"],
        },
    ).json()

    secret = "workday-hmac-secret"
    cfg = client.post(
        "/api/v1/integrations/configs",
        json={
            "provider": "workday",
            "name": "Workday Recruiting",
            "webhook_secret": secret,
        },
    )
    assert cfg.status_code == 201

    body = json.dumps(
        {
            "event_id": "wd-evt-1",
            "business_process_event": "offer_extended",
            "application_id": "wd-app-1",
            "candidate_id": "wd-cand-1",
            "requisition_id": "wd-req-1",
        }
    ).encode("utf-8")

    sig = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    resp = client.post(
        "/api/v1/integrations/workday/webhook",
        content=body,
        headers={"X-Workday-Signature": sig, "Content-Type": "application/json"},
    )
    assert resp.status_code == 200
    assert resp.json()["events_created"] == 1

    updated = client.get(f"/api/v1/applications/{app_record['id']}").json()
    assert updated["status"] == "offer_extended"
    assert updated["awaiting_party"] == "candidate"
