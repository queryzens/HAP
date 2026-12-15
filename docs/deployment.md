# Production Deployment Guide

This guide covers deploying the Hiring Accountability Platform (HAP) in a self-hosted production environment.

---

## 1. Required Production Environment Variables

Start from `.env.example` and configure the following before starting containers:

- **`DB_USER`, `DB_PASSWORD`, `DB_NAME`**: Use a strong, dedicated PostgreSQL password.
- **`AUTH_REQUIRED=true`**: Enforces JWT Bearer or `X-API-Key` authentication on all `/api/v1/*` routes.
- **`JWT_SECRET_KEY`**: Generate a cryptographically random 32+ byte secret (e.g. `openssl rand -hex 32`). Never use the development default in production.
- **`HAP_API_KEY`**: Set a strong service-to-service API key for internal scripts or integrations.
- **`CORS_ORIGINS`**: Comma-separated list of allowed frontend origins (e.g. `https://hap.yourcompany.com`).
- **`SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`**: Configure an SMTP relay so SLA reminders, escalations, and neutral candidate delay updates are delivered.

---

## 2. Start the Production Stack

```bash
cp .env.example .env
# Edit .env with production secrets
docker compose up -d --build
```

Services started:
- `postgres` (`postgres:16-alpine`) — persistent volume `hap_pgdata`
- `redis` (`redis:7-alpine`) — Celery broker/backend
- `backend` — runs `alembic upgrade head` then `uvicorn` as non-root `hapuser` on port `8000`
- `worker` — Celery worker + Beat scheduler running `hap.sweep_sla_timers` every 15 minutes
- `frontend` — Nginx serving the React SPA and proxying `/api/` to `backend:8000` on port `3000`

---

## 3. Initial Admin Bootstrap

Once the stack is healthy (`/ready` returns `{"status":"ready"}`), create the initial admin user (only permitted when zero admins exist):

```bash
curl -X POST http://localhost:8000/api/v1/auth/bootstrap \
  -H "Content-Type: application/json" \
  -d '{"email":"admin@yourcompany.com","full_name":"HAP Admin","password":"ChangeThisStrongPassword!"}'
```

Subsequent users are created by an authenticated admin via `POST /api/v1/stakeholders`.

---

## 4. Reverse Proxy, TLS & Backups

- **TLS Termination**: Place Nginx, Caddy, or Traefik in front of port `3000` (and `8000` if exposing the API externally) with HTTPS enabled.
- **Database Backups**: Schedule regular `pg_dump` backups of `HAP_DEV` / your production database.
- **Rate Limiting**: Built-in sliding-window rate limiting (`RATE_LIMIT_REQUESTS=60` per `RATE_LIMIT_WINDOW_SECONDS=60`) protects `/api/v1/auth/*` and `/api/v1/integrations/*/webhook`.
