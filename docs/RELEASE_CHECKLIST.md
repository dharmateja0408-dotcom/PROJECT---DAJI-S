# DAJIS Release Checklist

**Status at 20 December 2026: FEATURE-COMPLETE FOR CURRENT ACADEMIC SCOPE; PR #3, PR #4, AND PR #6 MERGED; LATEST GITHUB CI PASSED.** The latest local backend suite completed with 347 passing tests. PR #6 GitHub Actions run #7 passed both backend tests/migrations and frontend build/lint jobs. This is not a production-readiness or security-certification claim. Manual UI, responsive/accessibility, deployment, security, and operational checks remain open below.
The M7–M10 implementation, assistant rate limiting, and subsequent PR #6 Overview and Assistant fixes passed local validation and GitHub Actions CI. Passing CI is not a production-readiness or security-certification claim. Manual UI verification, deployment, and operational controls remain open below.

## 1. Repository and migration integrity

- [x] Review `git status` and inspect every changed/untracked file; the synchronized `main` working tree was clean.
- [x] Confirm the intended branch and remote base; local `main` is synchronized with `origin/main`.
- [x] Confirm a single Alembic head exists.
- [ ] Back up the database before applying migrations to any important dataset.
- [x] Apply all migrations to a clean disposable database.
- [x] Upgrade an existing database to the head revision.
- [x] Run `alembic check` and inspect schema drift.
- [x] Verify latest migration downgrade/re-upgrade on a disposable database.

## 2. Backend validation

- [x] Run the complete backend pytest suite (**347 passed**, 3 existing Starlette TestClient cookie deprecation warnings).
- [ ] Verify login, refresh, logout, disabled-user, and expired-token flows.
- [ ] Verify business role permissions for owner, manager, analyst, and viewer.
- [ ] Verify cross-business isolation for every new API family.
- [ ] Verify imports, duplicate handling, and file cleanup.
- [ ] Verify sales, inventory, customer, sentiment, availability, forecasting, and market analytics against known fixtures.
- [ ] Verify decision rules, independent evidence validation, deduplication, and lifecycle transitions.
- [x] Verify assistant conversation ownership, history retrieval, message validation, Ollama-unavailable behavior, malformed model output, and local-only endpoint rejection in the test suite.
- [ ] Verify reports are read-only and values match underlying analytics APIs.
- [x] Verify assistant per-user minute/hour rate limits, 429/Retry-After, user isolation, and blocking before analytics/Ollama inference.
- [ ] Review API errors for accidental secret or sensitive-data leakage.

## 3. Frontend validation

- [x] Run `npm run build`.
- [x] Run `npm run lint` and review warnings as well as errors (0 errors; 7 warnings recorded).
- [ ] Exercise every sidebar page with loading, empty, success, and failure states.
- [x] Manually verify Overview against imported business records: revenue, distinct transactions, average order value, low-stock count, daily revenue, top products, recent transactions, and rupee-axis formatting.
- [x] Manually verify the deterministic recorded-sales Assistant summary against known source values and its incomplete-coverage disclosure.
- [ ] Verify switching the active business refreshes page data and prevents stale cross-business display.
- [ ] Verify assistant conversation creation, history, follow-up messages, and failure recovery.
- [x] Verify CSV and JSON downloads contain expected data; CSV formula-injection protection added and build passed.
- [ ] Check responsive layouts and keyboard-accessible controls.

## 4. Local AI validation

- [ ] Verify the configured model exists in `ollama list`.
- [ ] Confirm AI services reject non-loopback Ollama URLs.
- [x] Test representative retail questions against independently known source values, including deterministic recorded-sales totals and incomplete-coverage limitations.
- [ ] Test prompt injection and unrelated questions; ensure the assistant stays within approved business context.
- [ ] Check that incomplete, stale, or unavailable data is described accurately.
- [ ] Review latency and memory consumption on target hardware.

## 5. Security, privacy, and operations

- [ ] Review secrets management and ensure `.env` is not tracked.
- [ ] Review CORS, cookies, TLS, trusted proxy, and production origin configuration.
- [ ] Review upload limits, parsing, storage permissions, and retention cleanup.
- [ ] Review logs for token, credential, review-text, and business-data exposure.
- [ ] Review database backup and restore on a disposable environment.
- [ ] Decide production hosting, database exposure, inference location, and data-retention policies.
- [ ] Perform dependency vulnerability and security review.

## 6. Documentation and release decision

- [ ] Confirm README, architecture, local development, security, limitations, and roadmap match the final implementation.
- [ ] Record test commands, results, environment, and known warnings.
- [ ] Resolve release-blocking defects.
- [ ] Tag the release only after required checks pass.
- [ ] Confirm the selected GitHub branch/PR contains the reviewed changes.
- [ ] Mark the project production-ready only after deployment and operational controls are verified.

## Current known status (2026-12-20)

- M6 Decision Hub and recommendation lifecycle are merged through PR #3; M7–M10 market intelligence, Assistant, reports, documentation, and CI are merged through PR #4. PR #6 merges the live-data Overview and Assistant sales-summary corrections into `main`.
- Assistant per-user rate limiting is implemented with PostgreSQL-backed atomic minute/hour counters (defaults: 10/minute and 60/hour), HTTP 429, and `Retry-After`.
- The local database was upgraded through `f3a9c2d7e1b5`; `alembic heads` reported one head and `alembic check` reported no new upgrade operations.
- Latest full backend suite: **347 passed, 3 existing Starlette TestClient cookie deprecation warnings**.
- Python `compileall`: passed.
- Frontend `npm run build`: passed; Vite reports a large JavaScript chunk warning (about 1.03 MB minified).
- Frontend `npm run lint`: 0 errors and 7 warnings in existing React components/hooks.
- Reports CSV/JSON downloads were manually confirmed with data; CSV formula-injection protection was added afterward and the frontend build passed.
- Current GitHub `main` merge commit for PR #6: `6708c0a86ff331f9352a55c17902558d1caba922`. PR #6 is merged; its latest GitHub Actions run #7 passed both jobs.
- Remaining pre-release checks: complete page-by-page empty/error-state testing, active-business switching, responsive and keyboard-accessibility validation, production security review, backup/restore verification, dependency audit, deployment, monitoring, and load testing.
- Production-only work remains: HTTPS/cookie configuration, deployment-origin and proxy review, backup/restore, dependency vulnerability review, observability, and operational load testing. Do not describe the project as production-ready until these are completed.
