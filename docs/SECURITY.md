# Security and Data Handling

## Authentication and authorization

- Protected API routes use the authenticated user established from the access token.
- Business resources require an active membership for the requested business.
- Roles are checked by route dependencies; the application uses owner, manager, analyst, and viewer roles.
- Business identifiers must be scoped through the existing permission layer and business-aware analytics services.
- Assistant conversation access must additionally be restricted to the conversation's creator and business.

## AI data boundary

- The assistant is configured for a loopback Ollama endpoint (`127.0.0.1`, `localhost`, or `::1`).
- Assistant answers are intended to be grounded in a server-created snapshot from fixed, read-only DAJIS analytics functions and validated recommendations.
- The model should not be given a database connection or arbitrary SQL/tool execution capability.
- Customer review text and business analytics included in prompts remain on the configured local Ollama service when the endpoint is correctly configured.
- Do not configure Ollama to a public or third-party endpoint; the AI services are intended to reject non-loopback URLs.

## AI assistant rate limiting

- Assistant message generation is limited per authenticated user, across all of that user's businesses.
- PostgreSQL stores one counter row per user; an atomic upsert keeps counters consistent across backend workers.
- Defaults are 10 assistant requests per minute and 60 per hour. Configure with `ASSISTANT_RATE_LIMIT_PER_MINUTE` and `ASSISTANT_RATE_LIMIT_PER_HOUR`.
- Rejected requests receive HTTP 429 and a `Retry-After` header. The request is rejected before its message is stored or analytics/Ollama inference runs.

## Secrets and local files

- Keep `.env`, JWT secrets, database passwords, and uploaded business files out of Git.
- Use strong environment-specific secrets.
- Restrict local access to the upload directory and PostgreSQL volume.
- Before sharing logs or bug reports, remove access tokens, passwords, customer personal information, and business-sensitive data.

## Production status

This document describes design safeguards; it is not a completed penetration test, formal security audit, privacy certification, or production approval. Before production use, review cookie settings, TLS termination, CORS/origin policy, database network exposure, backup encryption/retention, log redaction, upload storage permissions, rate-limit thresholds under expected traffic, dependency vulnerabilities, and access-control tests.
