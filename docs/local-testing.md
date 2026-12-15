# Local Setup & Testing Guide

This guide walks through running the Hiring Accountability Platform (HAP) locally and testing the end-to-end API, SLA engine, accountability scoring, notifications, and ATS webhooks using **Postman**, **Swagger UI**, or automated test suites.

---

## Prerequisites

- **Python 3.11+** (with `uv` or `pip`)
- **Node.js 20+** and `npm`
- **PostgreSQL 16+** (running locally)
- **Redis 7+** *(optional; only required when running Celery background workers)*

---

## 1. Environment & Database Setup

1. Copy `.env.example` to `.env` and set your PostgreSQL credentials:
   ```bash
   cp .env.example .env
   ```
2. Create the database in PostgreSQL if it does not already exist:
   ```bash
   psql "postgresql://postgres:your_password@localhost:5432/postgres" -c 'CREATE DATABASE "HAP_DEV";'
   ```

---

## 2. Start Backend & Frontend

### Backend (FastAPI)
```bash
cd backend
uv venv .venv
uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --reload
```
- **Swagger UI**: http://127.0.0.1:8000/docs
- **OpenAPI JSON** (for Postman import): http://127.0.0.1:8000/openapi.json
- **Readiness Check**: http://127.0.0.1:8000/ready (`{"status": "ready"}`)

### Frontend (React Dashboard)
In a second terminal:
```bash
cd frontend
npm install
npm run dev
```
- **Dashboard UI**: http://localhost:5173

### Create Your First Admin Account (Required to Sign In)
Because `AUTH_REQUIRED=true` by default, the Dashboard will ask you to sign in. Run this once to create the initial admin user:
```bash
curl -X POST http://127.0.0.1:8000/api/v1/auth/bootstrap \
  -H "Content-Type: application/json" \
  -d '{"email":"admin@hap.local","full_name":"HAP Admin","password":"AdminPassword123!"}'
```
Then sign in at **http://localhost:5173** using `admin@hap.local` / `AdminPassword123!`. *(Only allowed when zero admin accounts exist.)*

---

## 3. End-to-End Testing with Postman (Recommended)

### Import the Collection
1. Open **Postman** → click **Import**.
2. Paste `http://127.0.0.1:8000/openapi.json` and import it as a Postman Collection.
3. Set the collection base URL variable to `http://127.0.0.1:8000`.

### Execute Requests in Order
All `POST` requests use `Content-Type: application/json`. Because `AUTH_REQUIRED=true` by default, bootstrap your initial admin user first and use the returned `access_token` as `Authorization: Bearer <TOKEN>` (or set `AUTH_REQUIRED=false` in `.env` for unauthenticated local testing).

0. **Bootstrap Initial Admin** — `POST /api/v1/auth/bootstrap` *(only needed once; save `access_token`)*:
   ```json
   {
     "email": "admin@hap.local",
     "full_name": "HAP Admin",
     "password": "AdminPassword123!"
   }
   ```
   *(For subsequent sessions, call `POST /api/v1/auth/login` with `email` and `password`.)*

1. **Check Readiness** — `GET /ready` → expects `{"status": "ready"}`.
2. **Create SLA Policy** — `POST /api/v1/sla-policies`:
   ```json
   {
     "name": "Status Update 7d",
     "activity_type": "candidate_status_update",
     "duration_minutes": 10080,
     "business_days_only": true
   }
   ```
3. **Create a Recruiter** — `POST /api/v1/stakeholders` *(save returned `id` as `<RECRUITER_ID>`)*:
   ```json
   {
     "email": "recruiter@company.com",
     "full_name": "Alex Recruiter",
     "role": "recruiter"
   }
   ```
4. **Create a Candidate** — `POST /api/v1/candidates` *(save returned `id` as `<CANDIDATE_ID>`)*:
   ```json
   {
     "external_id": "cand-101",
     "email": "candidate@example.com",
     "full_name": "Aarav Sharma"
   }
   ```
5. **Create a Requisition** — `POST /api/v1/requisitions` *(save returned `id` as `<REQUISITION_ID>`)*:
   ```json
   {
     "external_id": "req-101",
     "title": "Senior Backend Engineer",
     "department": "Engineering",
     "recruiter_id": "<RECRUITER_ID>"
   }
   ```
6. **Create an Application** — `POST /api/v1/applications` *(save returned `id` as `<APPLICATION_ID>`)*:
   ```json
   {
     "external_id": "app-101",
     "candidate_id": "<CANDIDATE_ID>",
     "requisition_id": "<REQUISITION_ID>",
     "owner_stakeholder_id": "<RECRUITER_ID>"
   }
   ```
7. **Create an Accountability Rule** — `POST /api/v1/accountability/rules`:
   ```json
   {
     "name": "Overdue Status Update",
     "subject_group": "recruiter",
     "incident_type": "status_update_overdue",
     "points_delta": -10
   }
   ```
8. **Ingest an Overdue Event** — `POST /api/v1/events`:
   ```json
   {
     "external_event_id": "pm-evt-1",
     "source_system": "zoho_recruit",
     "event_type": "candidate.applied",
     "occurred_at": "2026-11-20T10:00:00Z",
     "candidate_id": "<CANDIDATE_ID>",
     "requisition_id": "<REQUISITION_ID>",
     "application_id": "<APPLICATION_ID>"
   }
   ```
   > Re-sending the exact same payload returns `200 OK` with `"duplicate": true` (idempotency check).
9. **Trigger SLA Sweep** — `POST /api/v1/sla-timers/sweep`.
10. **Verify Results**:
    - `GET /api/v1/sla-timers` (breached timer)
    - `GET /api/v1/accountability/scores/recruiter/<RECRUITER_ID>` (`-10` points with evidence)
    - `GET /api/v1/notifications` (`sla_breach_escalation` + `neutral_delay_update`)
    - `GET /api/v1/audit-logs` (hash-chained audit trail)
    - Open http://localhost:5173 to view everything in the Dashboard UI.

---

## 4. Testing ATS Webhooks (Zoho Recruit / Workday / Greenhouse)

1. Register an integration config via `POST /api/v1/integrations/configs`:
   ```json
   {
     "provider": "zoho_recruit",
     "name": "Zoho Recruit India",
     "webhook_secret": "my-secret"
   }
   ```
2. Send a webhook to `POST /api/v1/integrations/zoho_recruit/webhook` with header `X-Zoho-Webhook-Token: my-secret`:
   ```json
   {
     "event_id": "zoho-demo-1",
     "event_type": "stage_changed",
     "application_id": "app-101",
     "stage": "Technical Interview"
   }
   ```
   For **Workday**, register `"provider": "workday"` and send to `POST /api/v1/integrations/workday/webhook` with `X-Workday-Signature` (HMAC-SHA256) or `X-HAP-Webhook-Token`.

---

## 5. Automated Tests & Linters

```bash
# Backend
cd backend
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/pytest -v --cov=app --cov-fail-under=80

# Frontend
cd frontend
npm run lint
npm run build
npm test
```
