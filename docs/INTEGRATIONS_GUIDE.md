# DAJIS 2.0 — Integration Configuration Guide

## Supported Connectors

1. **Free / Local-Ready**: CSV & Excel Upload (`csv_excel_upload`), Custom Webhook Ingestion (`generic_webhook`), Generic Business REST API (`generic_rest_api`), WooCommerce (`woocommerce`), Supplier Portal API (`supplier_edi_api`).
2. **Optional Commercial (Require Authorization / Paid API Credentials)**: Square POS, Shopify, Petpooja Retail POS, TallyPrime Bridge, Zoho Books / Inventory, Lightspeed Retail, Authorized Marketplace Feed.

## Security Guarantees

- Credentials submitted through the UI or API are authenticated-encrypted at rest (`v2:` SHA-256 CTR + HMAC-SHA256) using `CREDENTIAL_ENCRYPTION_KEY` (or a key derived from `JWT_SECRET_KEY`).
- Masked hints (last 4 characters only) are returned to clients; plaintext secrets are never exposed via APIs or included in backups/audit logs.
- External connectors always start in `pending_auth` and are never displayed as `connected` until a real verification check succeeds.

## Webhook Setup

- Endpoint: `POST /api/v1/businesses/{business_id}/integrations/connections/{connection_id}/webhooks?event_type=sales.created`
- Required headers:
  - `X-Idempotency-Key`: unique event ID to guarantee idempotent ingestion
  - `X-DAJIS-Signature`: `sha256=<HMAC-SHA256 hex digest of raw body using webhook_secret>`
