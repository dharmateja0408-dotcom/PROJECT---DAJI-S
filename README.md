# DAJIS

## AI-Powered Retail Business Intelligence and Decision Support Platform

DAJIS is an intelligent business analytics and decision-support platform designed initially for supermarkets and grocery retailers.

It transforms retail business data into actionable insights using deterministic analytics, machine learning, sentiment analysis, market intelligence, predictive intelligence, and AI-assisted decision support.

## Quick Start

Run DAJIS locally with a single command.

### Prerequisites

Install the following before starting:

- Python 3.12
- Node.js 24 or newer and npm
- Docker Desktop or Docker Engine with Docker Compose
- A running Docker daemon

### Clone and launch

Open your terminal and execute:

```bash
git clone https://github.com/dharmateja0408-dotcom/PROJECT---DAJI-S.git DAJIS
cd DAJIS
python3.12 scripts/dev.py
```

The DAJIS launcher automatically:

1. Creates a local `.env` file from `.env.example` when one does not exist.
2. Generates local database and JWT secrets when template placeholders are present.
3. Detects and configures an available PostgreSQL host port.
4. Starts or reuses the PostgreSQL Docker Compose service.
5. Creates the backend Python virtual environment.
6. Installs backend dependencies.
7. Applies database migrations.
8. Installs frontend dependencies using `npm ci`.
9. Starts the FastAPI backend and React frontend.
10. Checks that the backend and frontend are responding.

### Open DAJIS

Once startup completes, open the frontend URL printed in the terminal.

Default URLs:

| Service | URL |
|---|---|
| DAJIS Frontend | http://127.0.0.1:5173 |
| Backend API | http://127.0.0.1:8000 |
| API Documentation | http://127.0.0.1:8000/docs |

The launcher automatically chooses another available frontend port between 5173 and 5190 if the default port is occupied. Backend port 8000 must be available.

On a fresh installation, register a new DAJIS account and create a business workspace. Existing local accounts and business data are not included in the GitHub clone.

### Stopping DAJIS

Press `Ctrl + C` in the terminal running the launcher.

The backend and frontend processes will stop. PostgreSQL remains running, and its database volume is preserved.

To stop PostgreSQL separately:

```bash
docker compose stop postgres
```

Do not use `docker compose down -v` unless you intentionally want to delete the database volume and its data.

## Optional: Enable Local AI

DAJIS uses Ollama for local AI inference.

Install Ollama from:

https://ollama.com/

Start Ollama and download the configured model:

```bash
ollama pull qwen3.5:4b
ollama list
```

The default configuration uses:

- Model: `qwen3.5:4b`
- Service URL: `http://127.0.0.1:11434`

Ollama is optional for launching the core application, but it is required for local AI inference features such as AI-assisted sentiment analysis and the DAJIS AI Assistant.

DAJIS is designed to use local inference rather than requiring a hosted LLM API key.

## Core Intelligence Engines

1. Sales Intelligence
2. Inventory Intelligence
3. Customer Intelligence
4. Sentiment Analysis
5. Market Intelligence
6. Predictive Intelligence
7. Recommendations and Decision Intelligence
8. DAJIS AI Assistant

## Key Features

- Retail sales and revenue analytics.
- Inventory monitoring and stock availability intelligence.
- Customer purchase and behavior analytics.
- Customer feedback sentiment analysis.
- Market and competitor intelligence.
- Predictive sales and demand forecasting.
- Evidence-backed business recommendations.
- Recommendation lifecycle tracking.
- AI-powered business intelligence assistant.
- Business reports and data exports.
- CSV and Excel data ingestion.
- Role-based business access control.
- Secure authentication and refresh-token sessions.
- Local AI inference through Ollama.

DAJIS is designed to distinguish recorded business facts from forecasts and recommendations. It avoids presenting unsupported estimates as verified business information.

## Technology Stack

| Component | Technology |
|---|---|
| Frontend | React, TypeScript |
| Backend | Python, FastAPI |
| Database | PostgreSQL |
| ORM | SQLAlchemy |
| Database Migrations | Alembic |
| Data Processing | Pandas, NumPy |
| Machine Learning | Scikit-learn |
| AI Inference | Ollama |
| Authentication | JWT, Refresh Tokens |
| Frontend Tooling | Vite, npm |
| Infrastructure | Docker, Docker Compose |
| Testing | Pytest |
| Version Control | Git, GitHub |
| CI/CD | GitHub Actions |

## Project Structure

```text
DAJIS/
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── db/
│   │   ├── schemas/
│   │   └── services/
│   │
│   ├── alembic/
│   ├── tests/
│   └── requirements.txt
│
├── frontend/
│   ├── src/
│   ├── public/
│   ├── package.json
│   └── package-lock.json
│
├── docs/
│   ├── ARCHITECTURE.md
│   ├── DATA_INGESTION.md
│   ├── LOCAL_DEVELOPMENT.md
│   ├── SECURITY.md
│   ├── KNOWN_LIMITATIONS.md
│   ├── ROADMAP.md
│   └── RELEASE_CHECKLIST.md
│
├── scripts/
│   └── dev.py
│
├── test-data/
├── docker-compose.yml
├── .env.example
└── README.md
```

## Development Principles

- Build modular and maintainable software.
- Validate uploaded business data before analysis.
- Protect business and customer information.
- Isolate data belonging to different businesses.
- Never fabricate analytics or market information.
- Separate deterministic analytics from AI-generated explanations.
- Ground AI-assisted decisions in verified business data.
- Prefer free and open-source technologies.
- Maintain automated tests and database migration consistency.

## Project Status

**Implementation status: M1–M10 feature-complete for the current academic project scope.**

The current DAJIS implementation includes core retail analytics, predictive intelligence, market intelligence, an evidence-backed Decision Hub, a local Ollama AI Assistant with PostgreSQL-backed per-user rate limits, and business intelligence reports with CSV and JSON exports.

Important merged development milestones:

- PR #3: Decision Hub and recommendation lifecycle.
- PR #4: Market intelligence, AI Assistant, reporting and documentation.
- PR #6: Live-data Overview and deterministic Assistant sales summaries.
- PR #7: Expired JWT access-token regression coverage.

### Validation status

- Backend automated test suite: **348 tests passed locally**.
- PR #7 CI checks: passed.
- Post-merge GitHub Actions run #12: backend tests and migrations passed; frontend production build and lint passed.
- Manual application smoke test: all sidebar modules checked.
- Authentication, refresh sessions and selected cross-business API isolation tests passed.

DAJIS is feature-complete for its current academic project scope, but **is not yet production-ready**.

Remaining production-readiness work includes a full API-wide security audit, responsive and accessibility validation, deployment configuration, backup and restore verification, dependency auditing, monitoring, and load testing.

## Documentation

- [System Architecture](docs/ARCHITECTURE.md)
- [Local Development Guide](docs/LOCAL_DEVELOPMENT.md)
- [Data Ingestion](docs/DATA_INGESTION.md)
- [Security and Data Handling](docs/SECURITY.md)
- [Known Limitations](docs/KNOWN_LIMITATIONS.md)
- [Development Roadmap](docs/ROADMAP.md)
- [Release Checklist](docs/RELEASE_CHECKLIST.md)

## Repository

**GitHub:** https://github.com/dharmateja0408-dotcom/PROJECT---DAJI-S

---

DAJIS — Retail Intelligence for Better Business Decisions.