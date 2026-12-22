# DAJIS 2.0 release verification

## Authentication deployment

Configure `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM_EMAIL`, and the appropriate
SMTP credentials and TLS setting. Set `PUBLIC_APP_URL` to the public HTTPS
frontend origin and enable `REFRESH_COOKIE_SECURE` for HTTPS deployments.
Set `APP_ENV=production` explicitly. Browser session restoration and renewal
require Web Locks in a secure context, including localhost for development.
Verify browser support and configure the proxy to avoid logging WebSocket
subprotocol credentials.
Registration fails with a delivery error when SMTP is unavailable. Verify
delivery and link redemption with a controlled mailbox before release.

The email ownership migration marks existing users verified to preserve their
access. New registrations require email verification. Existing access tokens
without a session identifier require a refresh or a fresh sign-in.

## Isolated regression verification

Use `backend/.venv` and explicitly set `DATABASE_URL` to the isolated
`dajis_v2_test` database. Confirm `SELECT current_database()` returns
`dajis_v2_test` before any migration or test command. The test suite refuses
collection without an explicit test database URL and verifies the connection.

From `backend`, run `python -m alembic upgrade head`,
`python -m alembic check`, and `python -m pytest` with that override.
From `frontend`, run `npm run lint` and `npm run build`.

The populated `dajis_v2_verify` database was deliberately left untouched.
Do not run the demo seed or automated tests against it. Release deployment
requires a separately reviewed migration procedure and backup for the intended
deployment database.

## Inventory semantics and rollback limits

Inventory accuracy remains unresolved. Business inventory imports identify a
single SKU/date without store or lot identity. Store snapshots allow optional
batch and lot numbers, but have no completeness flag, supersession key or
relationship to business snapshots. Their reserved and incoming quantities
have no reservation or PO-line lifecycle reference. The PO lines record
ordered and received quantities, but cannot establish whether a store's
incoming quantity already includes those lines.

Before changing stock calculations, agree on the authoritative source for each
store/SKU, whether a dated row replaces a whole store or a specific lot, how
partial imports and same-day corrections supersede earlier observations, and
how lots without identifiers are handled. Establish links from receipts and
incoming quantities to PO lines and from reservations to their active,
released, fulfilled, cancelled or expired states. Define how business totals
reconcile with store totals. Preserve unknown quantities as unknown until
those rules and relationships are available. Existing replenishment figures
can double-count historical snapshots and incoming quantities.

The briefing-width migration refuses downgrade while any generated_by value
exceeds 40 characters. Preserve those values and retain the wider column or
use a separately reviewed lossless rollback plan.

## Verification limitations

Automated email tests use mocked delivery. Browser QA used an isolated test
account and checked sign-in, refresh, sidebar destinations and consolidated
tabs. Real SMTP delivery, production HTTPS cookie behavior and microphone
permissions require environment-specific verification.

## Inventory safety gate and proposed data contract

Current implementation returns unverified for derived stock, valuation,
availability, incoming, risk and replenishment outputs. Source observations
remain visible with dates and optional lot identifiers. No schema migration
or data backfill establishes completeness. Recorded PO and supplier records
remain available independently. Historical availability observations can
support historical full-stockout evidence only when marked complete.

The following contract is **proposed** and is not implemented:

* Define whether an observation covers a whole store, a SKU or a specific
  lot. Record explicit scope, completeness, observation time, ingestion time,
  stable snapshot ID and superseded version. Define how same-time corrections
  and partial imports replace only the covered scope.
* Require business/store/SKU ownership and stable batch/lot identity where
  relevant. Decide how unidentified lots are handled. Deduplicate by source
  identity, never by quantity or date alone. Retain historical versions.
* Link receipts and returns to PO lines with quantities and lifecycle state.
  Calculate remaining incoming from valid open lines less reconciled receipts;
  define over-receipt and cancellation handling. Do not add snapshot incoming
  to PO incoming without explicit reconciliation.
* Link reservations to store/SKU/lot and commitment identity. Define active,
  released, fulfilled, cancelled and expired states and an authoritative expiry
  clock. Subtract only active commitments once.
* Define whether business observations are independent totals or derived store
  rollups. Reconcile them against stores without double counting. Link stock
  movements to their source, receipt and transfer counterparts and reconcile
  against an authoritative opening balance and closing observation.
* Agree freshness limits, completeness and reconciliation tolerances per source.
  Enable replenishment and inventory-dependent alerts only for validated scopes
  with reliable stock, active reservations, remaining incoming, demand coverage,
  units and lead times. Keep unknown inputs unknown and retain evidence.
