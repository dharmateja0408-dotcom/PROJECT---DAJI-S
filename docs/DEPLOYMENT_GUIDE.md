# DAJIS 2.0 — Deployment & Operations Guide

## Environment Variables

Copy `.env.example` to `.env` and set strong secrets:
- `DATABASE_URL` — PostgreSQL connection URL
- `JWT_SECRET_KEY` — 64+ char random hex secret
- `CREDENTIAL_ENCRYPTION_KEY` — optional dedicated key for integration credentials
- `CORS_ORIGINS` — comma-separated allowed frontend origins
- `REFRESH_COOKIE_SECURE=true` — enable under HTTPS in production
- `ENABLE_MONITORING_WORKER=true` — run scheduled proactive monitoring automatically
- `MONITORING_INTERVAL_SECONDS=900` — monitoring frequency (seconds)
- Optional: `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`
- Optional: `OLLAMA_BASE_URL`, `OLLAMA_MODEL`

## Running Migrations

```bash
cd backend
alembic upgrade head
```

## Running the Standalone Proactive Monitoring Worker

```bash
cd backend
python -m app.worker
```

## Health & Readiness Endpoints

- `GET /api/v1/health` — API liveness
- `GET /api/v1/health/database` — PostgreSQL connectivity
- `GET /api/v1/health/monitoring` — Proactive monitoring worker heartbeat & paused reason
