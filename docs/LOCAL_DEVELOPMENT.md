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

### Install or reuse the repository

On macOS/Linux, use the safe copy-and-paste command in the README Quick Start.
It runs from your home directory, clones only when `~/DAJIS` is absent, and
checks the repository root and origin before launching. Do not clone from
inside an existing DAJIS checkout. On Windows, use WSL with Docker integration;
native Windows startup has not been verified.

For an existing checkout, enter its root directory first.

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
12. Opens the selected frontend URL in a new tab in the default browser.

The launcher displays the frontend URL when startup succeeds. If opening the
browser fails, it prints a warning and the URL for manual use. DAJIS keeps running.

### Open the application

The default local addresses are:

| Service | URL |
|---|---|
| DAJIS Frontend | http://127.0.0.1:5173 |
| Backend API | http://127.0.0.1:8000 |
| API Documentation | http://127.0.0.1:8000/docs |

The frontend launcher selects another available port between `5173` and `5190` when the default frontend port is occupied.

Backend port `8000` must be available. On macOS/Linux, use `lsof -nP -iTCP:8000 -sTCP:LISTEN` to identify the listener. Stop only your own previous DAJIS launcher with `Ctrl+C`.

The PostgreSQL host port defaults to `5433`. The launcher can select another available port when necessary and configures the local database connection accordingly.

### First-time application setup

A fresh Git clone does not include another developer's local database, accounts, or business data.

On first launch:

1. Open the DAJIS frontend.
2. Configure email delivery as described under [Gmail verification email setup](#gmail-verification-email-setup).
3. Register and verify the six-digit code sent to your email.
4. Sign in and create a business workspace.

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

## Gmail verification email setup

Registration sends a six-digit code through SMTP. Password recovery continues
to use an email link. Codes expire after ten minutes and can be resent after
60 seconds. An unsuccessful delivery leaves the account pending so the user
can request another code.

1. Enable 2-Step Verification on the Gmail account and create an App Password
   in the Google Account security settings. Some managed accounts restrict
   App Passwords. Ask your administrator if the option is unavailable.
2. Edit your existing root `.env` locally. Set `SMTP_HOST=smtp.gmail.com`,
   `SMTP_PORT=587`, `SMTP_USE_TLS=true`, and set `SMTP_USERNAME` and
   `EMAIL_FROM` to the Gmail address. Set `SMTP_PASSWORD` to the App Password.
   Existing installations may also use `SMTP_FROM_EMAIL` as a fallback.
3. Keep the file private and out of Git. Do not put the App Password in source
   code or terminal commands. Set `PUBLIC_APP_URL` to the frontend origin.
4. Back up the local database before applying the new migration. Start DAJIS
   from the project root with `python3.12 scripts/dev.py`. The launcher applies
   migrations to the configured local database.
5. Open the frontend URL printed by the launcher, register with a mailbox you
   control, enter the received code, and sign in. If delivery fails, check the
   Gmail settings and request a new code after the cooldown.

Verification also checks the registration password. The browser keeps it in
memory for up to ten minutes during registration. After a page reload, enter
the password again. This prevents someone from activating a pending account
with a password chosen by another person.

## Important Notes

- DAJIS is intended for local development and academic evaluation.
- Local database files and credentials are not included in the GitHub repository.
- Each fresh clone can have its own local environment and database volume.
- Ollama is optional for core application startup.
- Do not expose local development services publicly.
- DAJIS is not yet production-ready.

---

DAJIS — Retail Intelligence for Better Business Decisions.

## Persistent configuration and recovery

The launcher stores local configuration in `~/Library/Application Support/DAJIS/local.env`
on macOS and `$XDG_CONFIG_HOME/DAJIS/local.env` on Linux, defaulting to
`~/.config/DAJIS/local.env`. Keep this file private. Existing checkout
configuration is copied without changing the original. A fresh checkout links
its `.env` to the persistent file. Conflicting copies stop startup so you can
reconcile them securely. Configure Gmail in the persistent file before starting
a fresh checkout. For an existing checkout, reconcile both copies securely.

The Compose project is `dajis-v2` and its PostgreSQL volume is
`dajis-v2_dajis_postgres_data`. Deleting only the checkout leaves these and
the persistent configuration intact. Clone again with the README command.
If credentials disagree with an existing volume, preserve the volume and
recover the matching configuration from a private backup. Do not delete volumes
to resolve authentication failures. The launcher checks database authentication
before applying migrations. This setup serves localhost only.

## Logical backup coverage

Version 3 logical backups include 29 business-scoped tables listed in
`backend/app/services/backup_service.py`, serialized in foreign-key order.
Businesses, users, memberships, integration credentials and events, private
conversations, audit logs and uploaded file bytes are excluded. Logical restore
is for recovery in the original database: the business and referenced users
must still exist with their original IDs. It is not a portable business export
or cross-installation migration. The JSON backup files are not encrypted;
restrict access to the backup directory. SHA-256 sidecars detect changes only
while the sidecars remain trusted. Retain separate PostgreSQL and uploaded-file
backups for complete recovery. Older logical backups require a reviewed
conversion and are rejected by the new verifier.

## Credential rotation

A PostgreSQL password change requires coordinated updates to the role,
persistent configuration and running services. Back up the database first.
JWT rotation invalidates existing access tokens and may affect stored encrypted
integration credentials when no separate encryption key is configured.
Preserve the old encryption key securely before rotating. Stop and restart
affected services in a controlled maintenance window and verify recovery.
