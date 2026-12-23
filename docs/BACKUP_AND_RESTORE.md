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

## Scope and recovery requirements

- Version 3 logical snapshots contain the 29 business-scoped tables in the backup manifest, serialized in foreign-key dependency order.
- They exclude the `businesses` and `users` records, memberships, audit logs, private conversations, integration credentials and events, and uploaded file bytes.
- Logical restore is intended for recovery within the original database. The target business and all referenced user records must already exist with their original IDs. This format is not a self-contained business export or a cross-installation migration package.
- JSON snapshots are stored on the local filesystem under `BACKUP_STORAGE_DIR`. They are not encrypted by the logical backup service. Restrict filesystem access and protect backup files as sensitive business data.
- SHA-256 verification detects changes when the checksum sidecar remains trusted. It does not encrypt the backup or authenticate it against an actor who can modify both the JSON file and its checksum sidecar.
- For complete recovery, maintain separate PostgreSQL database backups and backups of uploaded files. A database dump alone does not include files stored outside PostgreSQL.

## Full PostgreSQL Database Backups (Production)

When deploying with PostgreSQL (`docker compose`), additionally schedule native `pg_dump` / `pg_restore` backups:

```bash
docker compose exec -T postgres pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc > dajis-full.dump
# Verify restore on a staging database:
pg_restore --list dajis-full.dump
```
