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

## Local Setup (Backend)

1. Copy `.env.example` to `.env` and configure your PostgreSQL connection:
   ```bash
   cp .env.example .env
   ```
2. Ensure PostgreSQL is running and the target database (`HAP_DEV`) exists.
3. Install backend dependencies, run migrations, and start the API:
   ```bash
   cd backend
   uv venv .venv
   uv pip install --python .venv/bin/python -e ".[dev]"
   .venv/bin/alembic upgrade head
   .venv/bin/uvicorn app.main:app --reload
   ```
4. Run lint and tests:
   ```bash
   cd backend
   .venv/bin/ruff check .
   .venv/bin/ruff format --check .
   .venv/bin/pytest
   ```

---

*This README is updated continuously as each development phase is completed.*
