"""Production readiness tests for JWT authentication and role-based access control."""

from fastapi.testclient import TestClient


def test_unauthenticated_requests_rejected(unauth_client: TestClient) -> None:
    resp = unauth_client.get("/api/v1/stakeholders")
    assert resp.status_code == 401


def test_bootstrap_login_and_rbac_enforcement(unauth_client: TestClient) -> None:
    # 1. Bootstrap initial admin
    boot = unauth_client.post(
        "/api/v1/auth/bootstrap",
        json={
            "email": "admin@hap.local",
            "full_name": "System Admin",
            "password": "StrongPassword123!",
        },
    )
    assert boot.status_code == 201
    admin_token = boot.json()["access_token"]

    # Second bootstrap is blocked
    boot2 = unauth_client.post(
        "/api/v1/auth/bootstrap",
        json={
            "email": "attacker@hap.local",
            "full_name": "Attacker",
            "password": "StrongPassword123!",
        },
    )
    assert boot2.status_code == 409

    # 2. Admin creates an interviewer with a password
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    created = unauth_client.post(
        "/api/v1/stakeholders",
        headers=admin_headers,
        json={
            "email": "interviewer@hap.local",
            "full_name": "Dev Interviewer",
            "role": "interviewer",
            "password": "InterviewerPass123!",
        },
    )
    assert created.status_code == 201

    # 3. Wrong password returns 401
    bad_login = unauth_client.post(
        "/api/v1/auth/login",
        json={"email": "interviewer@hap.local", "password": "wrong"},
    )
    assert bad_login.status_code == 401

    # 4. Interviewer logs in and checks /auth/me
    login = unauth_client.post(
        "/api/v1/auth/login",
        json={"email": "interviewer@hap.local", "password": "InterviewerPass123!"},
    )
    assert login.status_code == 200
    int_token = login.json()["access_token"]
    int_headers = {"Authorization": f"Bearer {int_token}"}

    me = unauth_client.get("/api/v1/auth/me", headers=int_headers)
    assert me.status_code == 200
    assert me.json()["role"] == "interviewer"

    # 5. RBAC: Interviewer is forbidden from admin/recruiter-only endpoints (403)
    assert (
        unauth_client.post(
            "/api/v1/sla-policies",
            headers=int_headers,
            json={
                "name": "Unauthorized Policy",
                "activity_type": "interview_feedback",
                "duration_minutes": 60,
            },
        ).status_code
        == 403
    )
    assert unauth_client.get("/api/v1/audit-logs", headers=int_headers).status_code == 403

    # 6. Admin succeeds on the same endpoints and can update user access
    assert (
        unauth_client.post(
            "/api/v1/sla-policies",
            headers=admin_headers,
            json={
                "name": "Admin Policy",
                "activity_type": "interview_feedback",
                "duration_minutes": 60,
            },
        ).status_code
        == 201
    )
    assert unauth_client.get("/api/v1/audit-logs", headers=admin_headers).status_code == 200

    # Admin deactivates interviewer -> interviewer's token is rejected (401)
    user_id = created.json()["id"]
    deact = unauth_client.patch(
        f"/api/v1/stakeholders/{user_id}",
        headers=admin_headers,
        json={"is_active": False},
    )
    assert deact.status_code == 200
    assert deact.json()["is_active"] is False
    assert unauth_client.get("/api/v1/auth/me", headers=int_headers).status_code == 401
