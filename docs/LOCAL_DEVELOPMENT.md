# Local Development Guide

These steps describe the local development setup. They are not a production deployment guide.

## Prerequisites

- Python 3.12
- Node.js and npm compatible with the frontend lockfile
- Docker Desktop / Docker Engine with Compose
- Ollama for local sentiment and assistant inference

## Environment configuration

Create the root `.env` file next to `docker-compose.yml`. Do not commit it. Set the values required by the application, for example:

```dotenv
POSTGRES_DB=dajis
POSTGRES_USER=dajis_user
POSTGRES_PASSWORD=replace-with-a-strong-local-password
DATABASE_URL=postgresql+psycopg://dajis_user:replace-with-a-strong-local-password@127.0.0.1:5433/dajis
JWT_SECRET_KEY=replace-with-at-least-64-random-characters
REFRESH_COOKIE_SECURE=false
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=qwen3.5:4b
OLLAMA_TIMEOUT_SECONDS=180
```

Use environment-specific secrets. The JWT secret must satisfy the configured minimum length. Keep real secrets out of shell history, screenshots, issues, and Git.

## Start PostgreSQL

From the repository root:

```bash
docker compose up -d postgres
docker compose ps
```

Compose binds PostgreSQL to `127.0.0.1:5433` and uses the `dajis-postgres` container.

## Set up and migrate the backend

```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

For an existing environment, activate `backend/.venv` and run migrations after pulling/merging changes that add migrations. Inspect migrations and back up important databases before applying changes. Do not downgrade casually.

## Start local Ollama

Install/start Ollama using its official application, then:

```bash
ollama pull qwen3.5:4b
ollama list
```

The DAJIS AI services are designed to use a loopback Ollama URL. They do not require a hosted model API key. The model must be present locally and sufficient memory must be available.

## Start the frontend

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open the local Vite URL printed in the terminal. Vite proxies `/api` requests to `http://127.0.0.1:8000`.

## Recommended startup order

1. Start Docker/PostgreSQL.
2. Start Ollama and confirm the model is available.
3. Apply Alembic migrations and start FastAPI.
4. Start the Vite frontend.
5. Sign in and select the intended business before opening analytics, the assistant, or reports.

## Maintenance commands

From `backend/` with the virtual environment active:

```bash
alembic current
alembic heads
alembic check
pytest
```

From `frontend/`:

```bash
npm run build
npm run lint
```

The complete validation pass is tracked in [Release Checklist](RELEASE_CHECKLIST.md).
