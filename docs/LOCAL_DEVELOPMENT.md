# Local Development Guide

This guide explains how to set up and run DAJIS locally for development and academic evaluation.

It is not a production deployment guide.

## Prerequisites

Install the following tools before starting:

- **Python 3.12**
- **Node.js 24 or newer**
- **npm**
- **Docker Desktop** or Docker Engine with Docker Compose
- A running Docker daemon
- Git

Verify the installations:

```bash
python3.12 --version
node --version
npm --version
docker --version
docker compose version
```

Make sure Docker Desktop or the Docker daemon is running before launching DAJIS.

## Recommended Setup: One-Command Launcher

The DAJIS development launcher automates the local setup and startup process.

### Clone the repository

```bash
git clone https://github.com/dharmateja0408-dotcom/PROJECT---DAJI-S.git DAJIS
cd DAJIS
```

### Launch DAJIS

Run:

```bash
python3.12 scripts/dev.py
```

The launcher automatically:

1. Creates the root `.env` file from `.env.example` when one does not exist.
2. Generates local database and JWT secrets when template placeholders are present.
3. Configures an available PostgreSQL host port.
4. Starts or reuses the PostgreSQL Docker Compose service.
5. Creates the backend Python virtual environment.
6. Installs backend dependencies.
7. Applies Alembic database migrations.
8. Installs frontend dependencies using `npm ci`.
9. Starts the FastAPI backend.
10. Starts the React frontend using Vite.
11. Checks that the backend and frontend are responding.

The launcher displays the frontend URL when startup succeeds.

### Open the application

The default local addresses are:

| Service | URL |
|---|---|
| DAJIS Frontend | http://127.0.0.1:5173 |
| Backend API | http://127.0.0.1:8000 |
| API Documentation | http://127.0.0.1:8000/docs |

The frontend launcher selects another available port between `5173` and `5190` when the default frontend port is occupied.

Backend port `8000` must be available.

The PostgreSQL host port defaults to `5433`. The launcher can select another available port when necessary and configures the local database connection accordingly.

### First-time application setup

A fresh Git clone does not include another developer's local database, accounts, or business data.

On first launch:

1. Open the DAJIS frontend.
2. Register a new account.
3. Create a business workspace.
4. Sign in and begin using the application.

## Stopping DAJIS

To stop the development servers, press:

```text
Ctrl + C
```

The launcher stops the backend and frontend processes. PostgreSQL remains running, and its database volume is preserved.

To stop PostgreSQL separately:

```bash
docker compose stop postgres
```

Start it again using:

```bash
docker compose up -d postgres
```

**Database safety:** Do not run `docker compose down -v` unless you intentionally want to delete the PostgreSQL database volume and its data.

## Environment Configuration

The application uses a root-level `.env` file located beside `docker-compose.yml`.

The launcher creates this file automatically when it does not exist.

The `.env.example` template contains the configuration structure, including:

- PostgreSQL database credentials.
- Database connection URL.
- JWT authentication settings.
- Local Ollama service configuration.

The launcher generates local secrets when template placeholders are present and configures the database connection.

Keep `.env` private. Never commit real passwords, JWT secrets, or other credentials to GitHub.

For an existing development environment, preserve its `.env` file and local database. Do not replace working credentials or delete database volumes during routine updates.

## Optional: Enable Local AI with Ollama

Ollama is optional for starting the core DAJIS application.

It is required for local AI inference features, including AI-assisted sentiment analysis and the DAJIS AI Assistant.

### Install Ollama

Download and install Ollama:

https://ollama.com/

Start Ollama, then download the configured model:

```bash
ollama pull qwen3.5:4b
```

Verify the installed model:

```bash
ollama list
```

Default configuration:

| Setting | Value |
|---|---|
| Model | `qwen3.5:4b` |
| Ollama URL | `http://127.0.0.1:11434` |

DAJIS is designed to use local model inference without requiring a hosted LLM API key.

Model performance depends on the available system memory and hardware.

## Manual Development Workflow

The one-command launcher is the recommended setup.

For developers who want to run the services independently, the following manual workflow is also available.

### 1. Start PostgreSQL

From the repository root:

```bash
docker compose up -d postgres
docker compose ps
```

The Compose configuration publishes PostgreSQL to a localhost port. The default is `5433`, but the configured port may differ when another application is using it.

### 2. Set up the backend

From the repository root:

```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Return to the repository root before continuing:

```bash
cd ..
```

Ensure the root `.env` contains a valid database URL matching the PostgreSQL port and credentials.

Apply migrations:

```bash
cd backend
alembic upgrade head
```

Start the API:

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

The backend API is available at:

http://127.0.0.1:8000

### 3. Start the frontend

Open a second terminal from the repository root:

```bash
cd frontend
npm ci
npm run dev
```

Open the Vite URL printed in the terminal.

The frontend uses Vite's development proxy to forward `/api` requests to:

```text
http://127.0.0.1:8000
```

### 4. Development startup order

When starting services manually:

1. Start Docker and PostgreSQL.
2. Start Ollama if local AI features are needed.
3. Activate the backend virtual environment.
4. Apply database migrations.
5. Start FastAPI.
6. Start the Vite frontend.
7. Sign in and select the intended business workspace.

## Maintenance and Validation

### Backend checks

From the repository root:

```bash
cd backend
source .venv/bin/activate
```

Useful commands:

```bash
alembic current
alembic heads
alembic check
pytest
```

### Frontend checks

From the repository root:

```bash
cd frontend
```

Run the production build:

```bash
npm run build
```

Run lint:

```bash
npm run lint
```

### Database and migration precautions

When pulling changes that include database migrations:

1. Review the changes.
2. Back up important local data.
3. Apply migrations using `alembic upgrade head`.
4. Verify the current revision using `alembic current`.

Do not downgrade migrations or delete database volumes casually.

The complete validation process is documented in the [Release Checklist](RELEASE_CHECKLIST.md).

## Important Notes

- DAJIS is intended for local development and academic evaluation.
- Local database files and credentials are not included in the GitHub repository.
- Each fresh clone can have its own local environment and database volume.
- Ollama is optional for core application startup.
- Do not expose local development services publicly.
- DAJIS is not yet production-ready.

---

DAJIS — Retail Intelligence for Better Business Decisions.