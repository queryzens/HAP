# Hiring Accountability Platform (HAP)

> **No candidate should have to chase a company for an update, and every stakeholder involved in hiring should be accountable for their responsibilities.**

An **open-source, self-hosted, API-first Hiring Accountability Platform** that sits alongside your existing Applicant Tracking System (ATS) to bring transparency, SLA tracking, and evidence-based accountability to the recruitment process.

---

## Why HAP?

We are **not** building another ATS. HAP is an accountability layer that integrates with existing recruitment systems to solve:
- Candidates receiving no interview feedback or status updates.
- Recruiters failing to communicate decisions, delays, or requisition closures.
- Interviewers delaying feedback scorecards or cancelling last-minute.
- Hiring managers leaving candidates waiting without decisions.
- Unverified candidate no-shows or repeated last-minute rescheduling.

## Core Principles

- **Evidence-first**: Never penalize or disqualify based on incomplete or unverified data (e.g., a calendar event ending does not prove an interview occurred; silence does not mean rejection).
- **Transparent & Appealable**: Every score or SLA event is backed by evidence and supports disputes/appeals.
- **Self-Hosted & Privacy-First**: Companies retain full control of their recruitment data.

## Planned Architecture & Tech Stack

- **Backend**: Python, FastAPI, SQLAlchemy, Pydantic (Modular Monolith)
- **Database**: PostgreSQL + Alembic
- **Background Workers** *(Phase 3)*: Redis + Celery
- **Frontend** *(Phase 5)*: React + TypeScript
- **Deployment**: Docker & Docker Compose

## Roadmap

- [x] **Phase 0**: Architecture & MVP Design, PostgreSQL setup, GitHub & CI/CD setup
- [x] **Phase 1**: MVP Foundation (FastAPI, DB models, Event Ingestion API, Basic SLA Engine, Audit Log)
- [x] **Phase 2**: Accountability Engine (Scoring rules, evidence ledger, appeals)
- [x] **Phase 3**: Automation (Celery workers, SLA breach sweeps, email notifications, escalations)
- [x] **Phase 4**: Integrations (Google Calendar, Microsoft Outlook, ATS connectors)
- [x] **Phase 5**: React Dashboard (Leadership & Admin UI)
- [x] **Phase 6**: Open-Source Release (Docker Compose, full docs, contributor guide)

## Quick Start (Docker Compose)

1. Copy `.env.example` to `.env` and adjust any credentials:
   ```bash
   cp .env.example .env
   ```
2. Start PostgreSQL, Redis, FastAPI backend, Celery worker, and React dashboard:
   ```bash
   docker compose up --build
   ```
3. Access the services:
   - **Dashboard**: http://localhost:3000
   - **API & Swagger Docs**: http://localhost:8000/docs

## Branching & Contributing

- `master`: Production-ready releases
- `develop`: Integration branch for completed features
- `feature/*`: Short-lived feature branches branched from `develop` and merged back via Pull Request (auto-deleted upon merge)

See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md) for guidelines.

## Local Setup & Step-by-Step Testing Guide

### Prerequisites
- **Python 3.11+** (with `uv` or `pip`)
- **Node.js 20+** and `npm`
- **PostgreSQL 16+** (running locally)
- **Redis 7+** *(optional; only needed if running Celery background workers)*

### 1. Configure Environment & Database
1. Copy `.env.example` to `.env` and update your PostgreSQL credentials:
   ```bash
   cp .env.example .env
   ```
2. Create the database in PostgreSQL if it does not exist:
   ```bash
   psql "postgresql://postgres:your_password@localhost:5432/postgres" -c 'CREATE DATABASE "HAP_DEV";'
   ```

### 2. Start the Backend API
```bash
cd backend
uv venv .venv
uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --reload
```
- **Swagger / OpenAPI Docs**: http://127.0.0.1:8000/docs
- **Readiness Check**: http://127.0.0.1:8000/ready (returns `{"status":"ready"}`)

### 3. Start the Frontend Dashboard
In a second terminal:
```bash
cd frontend
npm install
npm run dev
```
- **Dashboard UI**: http://localhost:5173

### 4. End-to-End Local Testing Walkthrough
1. **Configure SLA Policies** in the Dashboard (`http://localhost:5173` → **9. SLA Policies**):
   - Add `Interview Feedback 48h` (`interview_feedback`, `2880` mins).
   - Add `Status Update 7d` (`candidate_status_update`, `10080` mins).
2. **Create Test Entities** in Swagger (`http://127.0.0.1:8000/docs`):
   - `POST /api/v1/stakeholders` — create a `recruiter` and copy the returned `id`.
   - `POST /api/v1/candidates` — create a candidate (`external_id: "cand-101"`, with `email`) and copy `id`.
   - `POST /api/v1/requisitions` — create a requisition (`external_id: "req-101"`, `recruiter_id`) and copy `id`.
   - `POST /api/v1/applications` — link the candidate and requisition (`external_id: "app-101"`, `owner_stakeholder_id`).
3. **Create an Accountability Rule & Ingest an Event**:
   - `POST /api/v1/accountability/rules` — e.g. `subject_group: "recruiter"`, `incident_type: "status_update_overdue"`, `points_delta: -10`.
   - `POST /api/v1/events` — send `candidate.applied` with an older `occurred_at` (e.g. 20 days ago) to simulate an overdue SLA. Re-sending the same `external_event_id` returns `200 OK` with `"duplicate": true`.
4. **Run SLA Sweep & Inspect Dashboard**:
   - Click **Run SLA Sweep** in the Dashboard header (or `POST /api/v1/sla-timers/sweep`).
   - Verify **SLA Violations**, **Recruiter Accountability** (`-10` points with evidence), **Candidate Communications** (neutral delay update + stakeholder escalation), and **Audit Logs** (hash-chained entries).
5. **Test ATS Webhooks** *(Zoho Recruit / Workday / Greenhouse)*:
   - `POST /api/v1/integrations/configs` — register `"zoho_recruit"` or `"workday"` with a `webhook_secret`.
   - Send a `POST /api/v1/integrations/zoho_recruit/webhook` (with `X-Zoho-Webhook-Token`) or `POST /api/v1/integrations/workday/webhook` (with `X-Workday-Signature` or `X-HAP-Webhook-Token`) and watch the application stage update in **2. Active Pipelines**.

### 5. Run Automated Tests & Linters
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

---

*This README is updated continuously as each development phase is completed.*
