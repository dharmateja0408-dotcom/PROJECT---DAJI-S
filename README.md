# DAJIS

## AI-Powered Retail Business Intelligence and Decision Support Platform

DAJIS is an intelligent business analytics platform designed initially
for supermarkets and grocery retailers.

It transforms retail business data into actionable insights using
deterministic analytics, machine learning, sentiment analysis,
market intelligence and AI-assisted decision support.

## Core Intelligence Engines

1. Sales Intelligence
2. Inventory Intelligence
3. Customer Intelligence
4. Sentiment Intelligence
5. Market Intelligence
6. Predictive Intelligence
7. Unified AI Decision Engine

## Technology Stack

- Frontend: React + TypeScript
- Backend: Python + FastAPI
- Database: PostgreSQL
- Data Processing: Pandas + NumPy
- Machine Learning: Scikit-learn
- AI: Local LLM through Ollama
- Infrastructure: Docker
- Version Control: Git + GitHub

## Development Principles

- Build modular and maintainable software.
- Validate all uploaded business data.
- Protect business and customer information.
- Isolate data belonging to different businesses.
- Never fabricate analytics or market information.
- Use verified analytics tools for AI-generated answers.
- Prefer free and open-source technologies.

## Project Status

**Implementation status: M1–M10 feature-complete; automated validation passed.**

As of 20 December 2026, the current DAJIS scope includes core retail analytics, predictive intelligence, market intelligence, an evidence-backed Decision Hub, a local Ollama AI Assistant with PostgreSQL-backed per-user rate limits, and business intelligence reports with CSV/JSON exports.

The M7–M10 release was merged into `main` through [PR #4](https://github.com/dharmateja0408-dotcom/PROJECT---DAJI-S/pull/4). The live-data Overview and Assistant sales-summary corrections were subsequently merged through [PR #6](https://github.com/dharmateja0408-dotcom/PROJECT---DAJI-S/pull/6). The latest PR #6 GitHub Actions run (#7) passed both jobs: backend tests and migrations, and frontend production build and lint. The latest local backend suite completed with **347 passing tests**. Frontend production build passed; lint reported 0 errors and 7 existing warnings.

DAJIS is feature-complete for its current academic project scope, but **is not yet production-ready**. Remaining work includes full manual UI/responsive/accessibility validation, deployment configuration, production security and operational hardening, backup/restore verification, dependency auditing and load testing. See the release checklist and known limitations before any production deployment.

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Local development](docs/LOCAL_DEVELOPMENT.md)
- [Security and data handling](docs/SECURITY.md)
- [Known limitations](docs/KNOWN_LIMITATIONS.md)
- [Development roadmap](docs/ROADMAP.md)
- [Release checklist](docs/RELEASE_CHECKLIST.md)
