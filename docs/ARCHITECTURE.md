# DAJIS — System Architecture

## 1. Product Overview

DAJIS is an AI-powered Retail Business Intelligence and Decision Support
Platform. Its first target users are supermarket and grocery retailers.

The platform converts retail data into verified business insights,
predictions and actionable recommendations.

DAJIS combines deterministic analytics, machine learning, customer
sentiment analysis, market intelligence and a natural-language AI assistant.

## 2. Initial Product Scope

- Target industry: Retail
- Initial business type: Supermarkets and grocery stores
- Data input: Excel, CSV and supported external integrations
- Architecture: Modular monolith
- Development approach: Local-first, zero-budget development
- AI approach: Deterministic analytics plus optional local LLM
- Database: PostgreSQL

## 3. Core Intelligence Engines

### 3.1 Sales and Operational Intelligence

Responsibilities:
- Revenue and sales analysis
- Gross profit calculations when cost data is available
- Transaction and order analysis
- Product and category performance
- Inventory levels and low-stock detection
- Inventory turnover when required data is available
- Customer purchase behaviour

### 3.2 Sentiment Intelligence

Responsibilities:
- Import customer feedback and product reviews
- Positive, negative and neutral sentiment classification
- Aspect-based sentiment analysis
- Product satisfaction analysis
- Complaint and issue identification
- Topic extraction
- Sentiment trend analysis
- Multilingual analysis when supported by validated models

Initial input: CSV and Excel feedback files.

### 3.3 Market Intelligence

Responsibilities:
- Competitor price comparisons
- Competitor promotion monitoring
- Market trend analysis
- Consumer preference analysis
- Seasonal trend analysis
- Product demand signals
- Market opportunity identification

Data rules:
- Use permitted APIs, licensed datasets and public sources.
- Record source, retrieval time and geographical context.
- Never invent competitor prices or market statistics.
- Display limitations when source coverage is incomplete.

### 3.4 Predictive Intelligence

Responsibilities:
- Sales forecasting
- Product demand forecasting
- Inventory demand prediction
- Customer churn risk estimation
- Product performance prediction

Predictions must include relevant evaluation metrics, time periods
and limitations. Use time-aware validation to prevent data leakage.

## 4. Unified AI Decision Engine

The decision engine combines verified outputs from the intelligence engines.

Example workflow:
1. Sales analytics identifies a decline in a product category.
2. Sentiment analysis identifies customer complaints about pricing.
3. Market intelligence identifies a lower observed competitor price.
4. The decision engine combines these findings.
5. DAJIS presents an evidence-backed explanation and possible actions.

This is an illustrative workflow, not a claim about actual market data.

Every recommendation should include:
- Recommendation title
- Explanation
- Supporting evidence and metrics
- Relevant time period
- Priority
- Expected benefit only when measurable
- Limitations and suggested actions

## 5. Application Architecture

The application will use a modular monolith.

Logical request flow:

User
  |
  v
React + TypeScript Frontend
  |
  v
FastAPI Backend
  |
  +--> Authentication and authorization
  |
  +--> Data ingestion and validation
  |
  +--> Sales and operational analytics
  |
  +--> Sentiment intelligence
  |
  +--> Market intelligence
  |
  +--> Predictive intelligence
  |
  +--> Unified decision engine
  |
  +--> AI assistant and approved tools
  |
  v
PostgreSQL Database

A local LLM may be connected through Ollama.
The deterministic analytics engine must remain functional without it.

## 6. Technology Stack

Frontend:
- React
- TypeScript
- Vite
- Tailwind CSS
- React Router
- Recharts
- Axios

Backend:
- Python 3.12
- FastAPI
- Pydantic
- SQLAlchemy
- Alembic

Database:
- PostgreSQL

Data processing:
- Pandas
- NumPy

Machine learning:
- Scikit-learn
- Additional libraries only when justified

Sentiment and NLP:
- Hugging Face Transformers
- Open-source NLP models
- Model selection based on language support, licence and performance

Local AI:
- Ollama
- A suitably small quantized model for local hardware

Infrastructure:
- Docker Compose
- Git
- GitHub

## 7. Backend Module Boundaries

The backend should contain clear modules for:
- Authentication
- Users and business memberships
- Data sources
- File uploads and data validation
- Sales analytics
- Inventory analytics
- Customer analytics
- Sentiment analysis
- Market analysis
- Predictive analytics
- Recommendations
- AI assistant
- Reports
- Audit logging

Keep business logic separate from HTTP route handlers.

## 8. Frontend Navigation

Initial application navigation:

1. Overview
2. Sales Intelligence
3. Inventory Intelligence
4. Customer Intelligence
5. Sentiment Analysis
6. Market Intelligence
7. Predictive Intelligence
8. Recommendations
9. DAJIS AI Assistant
10. Reports
11. Settings

Pages should use real backend data. Do not use fabricated metrics
as if they were actual business results.

## 9. Initial Database Design

The data model should support multiple independent retail businesses.

Core entities:
- users
- businesses
- business_memberships
- data_sources
- upload_jobs
- products
- product_categories
- customers
- sales_transactions
- sales_transaction_items
- inventory_records
- customer_feedback
- sentiment_results
- competitor_observations
- market_sources
- forecast_runs
- forecast_results
- recommendations
- conversations
- conversation_messages
- audit_logs

Use appropriate primary keys, foreign keys, indexes, timestamps
and business ownership relationships.

Every business-owned record must be scoped to its business.
Enforce tenant isolation in backend services and database queries.

This is an initial logical model. Final columns and constraints
must be designed before implementing database migrations.

## 10. Data Ingestion Pipeline

1. Accept CSV or Excel upload.
2. Validate file type and size.
3. Inspect available columns.
4. Preview records.
5. Detect missing, invalid and duplicate values.
6. Allow column mapping.
7. Normalize data into the agreed internal format.
8. Show validation errors and warnings.
9. Import only after user confirmation.
10. Record import history and status.

Never silently discard important data.

## 11. AI Assistant Rules

The AI assistant may:
- Understand natural-language business questions.
- Select approved backend analytics tools.
- Explain verified results.
- Summarize recommendations.
- Identify missing data.

The AI assistant must not:
- Execute unrestricted LLM-generated SQL.
- Invent revenue, profit or customer numbers.
- Invent competitor observations.
- Present predictions as guaranteed outcomes.
- Access another business's data.

Use approved parameterized backend tools with authorization checks.
The assistant must explain when data is insufficient.

## 12. Security and Reliability

- Secure password hashing.
- Authentication and role-based authorization.
- Business-level tenant isolation.
- Input validation and safe file handling.
- Secrets stored in environment variables.
- No API keys or passwords committed to Git.
- Audit important business operations.
- Use database migrations.
- Add automated tests for critical business logic.
- Log errors without exposing secrets or sensitive data.

## 13. Development Constraints

- Prefer free and open-source tools.
- Develop and test locally first.
- Avoid paid API dependencies.
- Avoid unnecessary microservices.
- Avoid premature optimization.
- Implement one milestone at a time.
- Review generated code before accepting it.
- Keep documentation updated.
- Verify every milestone with tests.

## 14. Current Status

Project workspace created.
Architecture documentation prepared.
Application implementation has not started.
