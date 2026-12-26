# DAJIS 2.0

## AI-Powered Retail Business Intelligence and Decision Support Platform

DAJIS (Data Analytics and Intelligence System) is an AI-powered Retail Business Intelligence and Decision Support Platform designed initially for supermarkets, grocery stores, and other retail businesses.

DAJIS transforms retail business data into meaningful insights through sales analytics, inventory intelligence, customer intelligence, sentiment analysis, market intelligence, predictive analytics, and AI-assisted decision support.

The platform combines deterministic analytics, machine-learning-based forecasting, evidence-backed recommendations, and optional local AI inference to help business owners understand business performance and make informed decisions.

**Project:** DAJIS 2.0  
**Project type:** Academic Software Project  
**Development approach:** Modular Monolith  
**Primary domain:** Retail Business Intelligence  
**Release status:** Verified and Frozen  
**Release version:** 2.0.0  
**Verification date:** 23 December 2026

---

## 1. Project Overview

Retail businesses generate substantial amounts of data through sales, inventory operations, customer feedback, and market activities. However, this information is often distributed across different systems and files, making it difficult for business owners to understand overall performance and identify operational problems.

DAJIS addresses this problem by bringing multiple retail intelligence capabilities into a unified platform.

The system allows users to upload business datasets, validate and import records, analyse retail performance, examine customer feedback, monitor inventory, explore predictive insights, and review evidence-backed recommendations.

DAJIS is designed to distinguish actual recorded business information from predictions, assumptions, and AI-generated explanations.

## 2. Objectives

The primary objectives of DAJIS are:

- Provide a unified retail business intelligence platform.
- Analyse historical sales and revenue performance.
- Monitor inventory levels and identify low-stock products.
- Understand customer feedback and sentiment.
- Provide market and competitor intelligence using available observations.
- Generate sales and product forecasts based on historical data.
- Provide evidence-backed recommendations and decision support.
- Enable natural-language interaction through an AI assistant.
- Support secure business data management and role-based access.
- Maintain data integrity, validation, and business isolation.

## 3. Key Features

### 3.1 Overview Dashboard

Provides a consolidated view of available business performance information.

Features include:
- Business performance indicators.
- Revenue and sales summaries.
- Transaction information.
- Product performance.
- Inventory indicators.
- Recent business activity.

### 3.2 Sales Intelligence

Analyses historical retail sales records to help understand business performance.

Features include:
- Sales and revenue analysis.
- Transaction analysis.
- Product performance analysis.
- Category-level insights.
- Sales trends over selected periods.
- Recorded sales summaries.

### 3.3 Inventory Intelligence

Helps businesses monitor available inventory information.

Features include:
- Inventory snapshot management.
- Product stock monitoring.
- Low-stock identification.
- Reorder-level comparison.
- Inventory-related analytics.

Inventory information depends on uploaded or recorded stock data. A historical snapshot should not be interpreted as a live inventory feed.

### 3.4 Customer Intelligence

Provides insights from available customer and feedback information.

Features include:
- Customer-related analytics.
- Feedback analysis.
- Customer behaviour insights where supporting records are available.
- Customer satisfaction indicators.

### 3.5 Sentiment Analysis

Uses supported AI/NLP processing to analyse customer feedback.

Features include:
- Positive, negative, and neutral sentiment analysis.
- Feedback classification.
- Customer complaint identification.
- Common feedback themes.
- Sentiment-related insights.

AI-assisted analysis can require the optional local Ollama service.

### 3.6 Market Intelligence

Provides market and competitor-related analysis using available business observations.

Features include:
- Competitor observations.
- Product price comparisons.
- Market-related trends.
- Competitive positioning insights.
- Market opportunity analysis where supporting observations exist.

Market comparisons depend on registered competitors, mapped products, observation quality, source provenance, and data freshness. DAJIS does not claim to provide a guaranteed real-time external market-price feed.

### 3.7 Predictive Intelligence

Uses available historical business data to generate forecasts and predictive insights.

Features include:
- Sales forecasting.
- Product-level forecasting.
- Forecast readiness assessment.
- Historical coverage evaluation.
- Predictive outputs with limitations and supporting context.

Forecasting depends on the availability and quality of historical data.

The baseline readiness requirement is 28 days of historical coverage, with 90 days recommended for stronger analysis.

Advanced stockout-adjusted demand estimation and reorder recommendations remain gated when independent availability evidence and coverage requirements are insufficient.

Predictions are estimates, not guaranteed outcomes or automatic purchase orders.

### 3.8 Decision Support and Recommendations

Combines business intelligence outputs into evidence-backed decision-support information.

Features include:
- Decision context.
- Business performance evidence.
- Recommendation generation.
- Recommendation tracking and lifecycle management.
- Supporting metrics and explanations.
- Limitations and data-quality context.

Recommendations should be evaluated against their underlying business evidence before decisions are made.

### 3.9 DAJIS AI Assistant

Provides natural-language interaction with the DAJIS platform.

Features include:
- Business-related questions.
- Analytics explanations.
- Sales summaries.
- Decision-support explanations.
- Conversational interaction.
- Context-aware business assistance.

The local AI assistant uses Ollama and a configured language model. Its responses are grounded in available DAJIS analytics and validated decision context.

The assistant is not intended to execute arbitrary SQL queries or modify business records.

AI-generated explanations may contain errors and should be checked against underlying business information.

### 3.10 Reports and Exports

Provides access to business reports.

Features include:
- Business analytics reports.
- Report viewing.
- CSV exports.
- JSON exports.

Reports represent read-only snapshots of available analytics information.

### 3.11 Secure Authentication and Business Management

DAJIS includes authentication and access-control functionality.

Features include:
- User registration.
- Email OTP verification.
- Secure password handling.
- JWT access tokens.
- Refresh-token sessions.
- Session management.
- Business and organization management.
- Owner, Manager, Analyst, and Viewer roles.
- Business-level data isolation.
- Shared database-backed rate limiting.

### 3.12 Business Data Integration

DAJIS supports uploaded business datasets and has an integration framework for optional external data connections.

External integrations require supported configurations, permissions, and credentials. A connector listed in the application should not be interpreted as an already authenticated or operational connection.

---

## 4. Data Import and Validation

DAJIS supports CSV and XLSX file imports.

The supported dataset types are:

| Dataset | Required Fields |
|---|---|
| Products | sku, product_name, selling_price |
| Sales | transaction_id, transaction_date, sku, quantity, unit_price, net_amount |
| Inventory | snapshot_date, sku, quantity_on_hand |
| Customer Feedback | feedback_id, submitted_at, rating, review_text |
| Product Availability | availability_date, sku, observed_minutes, available_minutes, observation_complete |

Additional optional fields are supported for the relevant datasets.

### Import Process

1. Select the business dataset type.
2. Upload a CSV or XLSX file.
3. Parse and validate the uploaded file.
4. Review the validation summary.
5. Inspect preview records and validation issues.
6. Confirm the import.
7. Store normalized business records.
8. Maintain import history and metadata.

DAJIS requires explicit user confirmation before importing valid business records.

### Data Validation and Security

- CSV and XLSX support.
- Maximum upload size of 20 MB.
- Maximum 100,000 data rows per file.
- Header normalization.
- Required-column validation.
- Row-level validation.
- Date and numeric format validation.
- Duplicate file detection.
- Business-specific record validation.
- Transactional import confirmation.
- Import history and validation reporting.

**Recommended import order:**

1. Products.
2. Sales.
3. Inventory.
4. Product Availability.
5. Customer Feedback.

Products should be imported before sales, inventory, and availability datasets because those records reference product SKUs.

---

## 5. System Architecture

DAJIS uses a modular-monolith architecture.

The frontend communicates with the backend through REST APIs. The backend manages authentication, authorization, data validation, business logic, analytics, predictive services, and database access.

### Logical Architecture

```text
             BUSINESS USER
                   |
                   v
          REACT + TYPESCRIPT
               FRONTEND
                   |
                   v
              FASTAPI
              BACKEND
                   |
       +-----------+-----------+
       |           |           |
       v           v           v
 Authentication  Data       Business
 & Permissions   Ingestion  Management
       |           |           |
       +-----------+-----------+
                   |
                   v
          INTELLIGENCE LAYER
                   |
       +-----------+-----------+
       |           |           |
       v           v           v
     Sales     Inventory   Customer
  Intelligence Intelligence Intelligence
       |           |           |
       +-----------+-----------+
                   |
       +-----------+-----------+
       |           |           |
       v           v           v
    Sentiment    Market    Predictive
   Intelligence Intelligence Intelligence
       |           |           |
       +-----------+-----------+
                   |
                   v
           DECISION SUPPORT
                   |
                   v
             AI ASSISTANT
                   |
                   v
              POSTGRESQL
```

The AI Assistant can use the optional local Ollama service for model inference.

Deterministic business analytics and database operations remain separate from model-generated explanations.

---

## 6. Technology Stack

| Component | Technology |
|---|---|
| Frontend | React |
| Programming Language | TypeScript |
| Frontend Build Tool | Vite |
| Backend | Python |
| Backend Framework | FastAPI |
| Database | PostgreSQL |
| ORM | SQLAlchemy |
| Database Migrations | Alembic |
| Data Validation | Pydantic |
| Authentication | JWT and Refresh Tokens |
| Local AI Inference | Ollama |
| File Processing | CSV and XLSX |
| Frontend Testing | Node.js Test Runner |
| Backend Testing | Pytest |
| Infrastructure | Docker and Docker Compose |
| CI | GitHub Actions |
| Version Control | Git and GitHub |

---

## 7. Security and Data Protection

DAJIS incorporates security controls across authentication, API access, business data management, file uploads, and external integrations.

Implemented security measures include:

- Email-based OTP account verification.
- Secure password hashing.
- JWT-based authentication.
- Refresh-token session management.
- Role-based business authorization.
- Business-level data isolation.
- Shared PostgreSQL-backed API rate limiting.
- Request validation.
- Secure file upload and validation.
- Integration endpoint security and SSRF protections.
- Backup integrity verification.
- Database transaction safety.
- Protected local configuration and secrets.

Security implementation does not represent formal security certification or an independent penetration test.

---

## 8. Technology and Project Requirements

### Minimum Development Requirements

- Python 3.12.
- Node.js 24 or newer.
- npm.
- Docker Desktop or Docker Engine.
- Docker Compose.
- Git.
- macOS or Linux environment.

Windows users can use WSL with Docker integration. Native Windows startup has not been verified.

### Optional AI Requirement

Ollama is required for the local AI inference features.

The default configured model is:

`qwen3.5:4b`

Ollama can be downloaded from:

https://ollama.com/

The core application can start without Ollama, but features depending on local model inference will not be available.

---

## 9. Installation and Quick Start

Install the following before starting:

- Python 3.12
- Node.js 24 or newer and npm
- Docker Desktop or Docker Engine with Docker Compose
- A running Docker daemon

### Step 1: Install Prerequisites

Verify the installed tools:

```bash
python3.12 --version
node --version
npm --version
docker --version
docker compose version
```

Start Docker Desktop before launching DAJIS.

### Step 2: Clone or Reuse the Repository and Launch DAJIS

Run the following block in Terminal from any directory. It uses `~/DAJIS` as the checkout location and starts the application after validating the repository:

```bash
(
  REPO_URL="https://github.com/dharmateja0408-dotcom/PROJECT---DAJI-S.git"
  TARGET="$HOME/DAJIS"

  if [ -e "$TARGET" ]; then
    ORIGIN="$(git -C "$TARGET" remote get-url origin 2>/dev/null)" || {
      printf 'Safety stop: %s exists but is not a Git checkout with an origin.\n' "$TARGET" >&2
      exit 1
    }
    case "$ORIGIN" in
      "https://github.com/dharmateja0408-dotcom/PROJECT---DAJI-S.git"|"https://github.com/dharmateja0408-dotcom/PROJECT---DAJI-S"|"git@github.com:dharmateja0408-dotcom/PROJECT---DAJI-S.git"|"ssh://git@github.com/dharmateja0408-dotcom/PROJECT---DAJI-S.git")
        ;;
      *)
        printf 'Safety stop: unexpected Git origin for %s: %s\n' "$TARGET" "$ORIGIN" >&2
        exit 1
        ;;
    esac
  else
    git clone "$REPO_URL" "$TARGET" || exit 1
  fi

  cd "$TARGET" || exit 1
  REPO_ROOT="$(git rev-parse --show-toplevel 2>/dev/null)" || {
    printf 'Safety stop: could not verify the Git repository root.\n' >&2
    exit 1
  }
  CURRENT_DIR="$(pwd -P)"
  if [ "$REPO_ROOT" != "$CURRENT_DIR" ]; then
    printf 'Safety stop: expected the repository root %s, but Git reported %s.\n' "$CURRENT_DIR" "$REPO_ROOT" >&2
    exit 1
  fi

  python3.12 scripts/dev.py
)
```

The block clones the repository only when `~/DAJIS` does not exist. If that path already exists, it checks that the Git origin belongs to this DAJIS repository and confirms that startup is being run from the repository root. It stops rather than overwriting an unrelated directory or checkout.

For an existing checkout, the block does **not** pull changes, switch branches, reset files, or delete local data. It launches the currently checked-out version. Review and update the checkout deliberately before starting when you need the latest repository version.

If you are already in the verified repository root, the direct launcher command is:

```bash
python3.12 scripts/dev.py
```

The launcher prepares private local configuration, starts or reuses PostgreSQL, creates the backend virtual environment, installs required backend and frontend dependencies, checks database connectivity, applies Alembic migrations, starts FastAPI and Vite, checks service health, and attempts to open DAJIS in your default browser.

### Step 3: Open DAJIS

Default local URLs:

| Service | URL |
|---|---|
| Frontend | http://127.0.0.1:5173 |
| Backend API | http://127.0.0.1:8000 |
| API Documentation | http://127.0.0.1:8000/docs |

The launcher can select another available frontend port between `5173` and `5190` when the default is occupied. Always use the frontend URL printed by the launcher.

### Step 4: Register and Verify

Before registering, configure email delivery as described in [Gmail verification email setup](docs/LOCAL_DEVELOPMENT.md#gmail-verification-email-setup). Use a Gmail App Password when following that guide; do not use your normal Gmail password. Keep SMTP credentials in the private local configuration and never commit them to Git.

If SMTP is not configured, the core application can start, but DAJIS cannot deliver registration OTP or account-recovery emails.

1. Open the DAJIS frontend.
2. Register a new account.
3. Complete email OTP verification.
4. Log in.
5. Create a business workspace.
6. Start uploading business datasets.

### Important Database Safety Notice

The official launcher applies database migrations and uses the local database configuration.

Before launching an existing installation, back up important data and inspect the configuration. Never delete existing PostgreSQL volumes as a routine troubleshooting step.

To stop the application, press `Ctrl + C` in the terminal running the launcher.

For more information, refer to [Local Development Guide](docs/LOCAL_DEVELOPMENT.md).

---

## 10. Project Structure

```text
DAJIS/
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   └── routes/
│   │   ├── core/
│   │   ├── db/
│   │   │   └── models/
│   │   ├── schemas/
│   │   └── services/
│   │       ├── ingestion/
│   │       └── integrations/
│   │
│   ├── alembic/
│   │   └── versions/
│   ├── tests/
│   └── requirements.txt
│
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   └── lib/
│   ├── public/
│   ├── tests/
│   ├── package.json
│   └── package-lock.json
│
├── docs/
│   ├── ARCHITECTURE.md
│   ├── DATA_INGESTION.md
│   ├── LOCAL_DEVELOPMENT.md
│   ├── SECURITY.md
│   ├── KNOWN_LIMITATIONS.md
│   └── ROADMAP.md
│
├── scripts/
│   ├── dev.py
│   └── local_config.py
│
├── test-data/
│
├── .github/
│   └── workflows/
│
├── docker-compose.yml
├── .env.example
└── README.md
```

---

## 11. Testing and Verification

DAJIS 2.0 completed its final technical verification and project freeze on **23 December 2026**.

### Final Automated Test Results

| Test Category | Result |
|---|---:|
| Backend Test Suite | 423 Passed |
| Frontend Tests | 13 Passed |
| Launcher Tests | 9 Passed |
| Frontend Production Build | Passed |
| Python Compilation | Passed |
| Alembic Migration Checks | Passed |
| Git Whitespace Checks | Passed |
| Database Backup and Restore Verification | Passed |
| Real Email OTP Verification | Passed |

### Code Quality

- Frontend lint: 0 errors and 19 warnings.
- Backend: 3 Starlette TestClient cookie deprecation warnings.
- Database migration chain: one Alembic head.
- Both local DAJIS databases were verified at the final migration revision.

The recorded GitHub Actions CI checks for PR #10 also passed.

The final verification included application startup, API health checks, database verification, email OTP delivery and redemption, backup integrity, isolated restore testing, and end-to-end functionality checks.

### Final Project State

**DAJIS 2.0 — VERIFIED AND FROZEN**

Release version: `v2.0.0`

The codebase and local release baseline were frozen after successful verification.

This is an academic project release baseline, not a public production deployment or formal security certification.

---

## 12. Known Limitations

DAJIS results depend on the quality and completeness of the available business data.

Important limitations include:

- Analytics represent the business records available to DAJIS.
- Sales coverage declarations are authorized-user assertions and do not independently verify POS completeness.
- Inventory snapshots are point-in-time records, not guaranteed live stock feeds.
- Missing availability observations mean stock availability is unknown.
- Predictive outputs are estimates and depend on historical data coverage.
- Advanced stockout-adjusted demand modelling and reorder intelligence remain gated when supporting availability evidence is insufficient.
- Market intelligence depends on available competitor observations and their provenance.
- Market comparisons should not be treated as guaranteed real-time market prices.
- Local AI-generated explanations may contain errors.
- Browser-based voice functionality depends on browser and device support.
- Business-data backups are not necessarily full portable installation backups containing every account, credential, or uploaded source file.

DAJIS should not invent or present unsupported statistics as verified business intelligence.

For additional details, see [Known Limitations](docs/KNOWN_LIMITATIONS.md).

---

## 13. Documentation

- [System Architecture](docs/ARCHITECTURE.md)
- [Local Development Guide](docs/LOCAL_DEVELOPMENT.md)
- [Data Ingestion](docs/DATA_INGESTION.md)
- [Security and Data Handling](docs/SECURITY.md)
- [Known Limitations](docs/KNOWN_LIMITATIONS.md)
- [Development Roadmap](docs/ROADMAP.md)

---

## 14. Repository

**GitHub Repository:**

https://github.com/dharmateja0408-dotcom/PROJECT---DAJI-S

---

## DAJIS 2.0

**Retail Intelligence for Better Business Decisions.**
