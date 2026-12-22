# DAJIS 2.0 — Backup & Restore Guide

## Business-Scoped Logical Snapshots (Built-In)

DAJIS 2.0 provides built-in checksummed JSON backup/restore via API and UI (**Organization & Stores → Backup & Restore**, owner role only):

- **Create**: `POST /api/v1/businesses/{business_id}/backups`
  - Writes `dajis-<id>-<timestamp>-<rand>.json` + `.sha256` inside `BACKUP_STORAGE_DIR` (`var/backups/` by default).
  - Excludes sealed integration credentials for security.
- **Verify**: `POST /api/v1/businesses/{business_id}/backups/{backup_id}/verify`
  - Validates tenant ownership, SHA-256 checksum, schema version, and per-table record counts.
- **Restore**: `POST /api/v1/businesses/{business_id}/backups/{backup_id}/restore`
  - Supports `{"dry_run": true}` (safe preview) and `{"dry_run": false}` (restores missing rows idempotently).

## Full PostgreSQL Database Backups (Production)

When deploying with PostgreSQL (`docker compose`), additionally schedule native `pg_dump` / `pg_restore` backups:

```bash
docker compose exec -T postgres pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc > dajis-full.dump
# Verify restore on a staging database:
pg_restore --list dajis-full.dump
```
