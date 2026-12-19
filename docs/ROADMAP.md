# DAJIS — Development Roadmap and Status

**Status snapshot: 20 December 2026.** This roadmap reflects the implementation merged into GitHub `main` through commit `6708c0a`.

## M1 — Foundation

**Implementation status: complete.** FastAPI, React/TypeScript, PostgreSQL, SQLAlchemy, Alembic, Docker Compose, and health endpoints are in place.

## M2 — Authentication and Business Management

**Implementation status: complete.** User authentication, refresh sessions, business registration, business memberships, role checks, and business-scoped access are implemented.

## M3 — Data Ingestion

**Implementation status: complete.** CSV/XLSX ingestion, validation, mapping, import tracking, and data quality handling are implemented.

## M4 — Core Business Analytics

**Implementation status: complete.** Sales, inventory, and customer feedback analytics use business-scoped services. Inventory calculations use the latest available snapshot per SKU rather than adding historical snapshots together.

## M5 — Dashboard and Predictive Foundations

**Implementation status: implemented.** The React dashboard is connected to the analytics APIs. Revenue forecasting, observed product-sales forecasting, sales coverage readiness, and product availability evidence are available. Forecasts describe recorded sales patterns; they are not guaranteed demand or revenue outcomes.

## M6 — Sentiment Intelligence and Decision Tracking

**Implementation status: implemented.** Customer sentiment analysis uses the locally configured Ollama endpoint. Evidence-backed recommendations and recommendation lifecycle tracking are implemented. Sentiment scope and model limitations are exposed to the decision context.

## M7 — Market Intelligence

**Implementation status: complete for the current project scope.** Competitor and source registries, SKU mappings, verified observations, comparison and market insight services, coverage/freshness details, and MKT-001 market price-position alerts are merged into `main` through PR #4. Market observations are not a live market feed.

## M8 — Predictive Intelligence Expansion

**Implementation status: foundational forecasting is already implemented under M5.** Further predictive work such as reliable customer churn modelling or stockout-adjusted unconstrained demand forecasting is not claimed as complete. These require suitable source data and separate evaluation.

## M9 — Unified AI Decision Engine

**Implementation status: implemented and merged.** The Decision Hub combines analytics context with deterministic, independently validated recommendations. It includes market signals, business/user-scoped conversation history, and a local Ollama assistant using fixed, read-only analytics results and validated recommendations. PR #6 adds deterministic recorded-sales summaries and routes custom-period or extended-analysis requests through the context-aware assistant.

## M10 — Quality, Reports, and Release

**Implementation status: complete for the current academic project scope.** M10 includes the read-only report API, browser-side CSV/JSON exports, architecture and operational documentation, release documentation, and GitHub Actions CI. Production security review, manual UI/accessibility validation, performance testing, deployment, and operational verification remain outstanding.

## Release gate

DAJIS is not considered production-ready until the [release checklist](RELEASE_CHECKLIST.md) is completed, the test results are reviewed, outstanding defects are fixed, and deployment/security decisions are documented.

## Working principles

- Reuse approved business-scoped analytics services; do not duplicate metric calculations in the assistant or report layer.
- Never treat missing, stale, partial, or unknown data as zero or as verified fact.
- Distinguish historical observations, forecasts, market signals, and deterministic recommendations.
- Keep Ollama local and restrict assistant data access to approved read-only services.
- Do not claim an implementation is tested or production-ready until the corresponding validation has been performed.
