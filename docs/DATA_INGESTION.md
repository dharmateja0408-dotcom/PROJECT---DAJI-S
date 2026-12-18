# DAJIS M3 — Business Data Ingestion Architecture

## 1. Objective

Build a secure, business-isolated ingestion pipeline for retail
business data. Support CSV and XLSX uploads, validation, preview,
explicit confirmation, normalized storage, and import history.

No business records are imported until the user explicitly confirms
a fully valid import.

## 2. Initial dataset types

### Products
Required:
- sku
- product_name
- selling_price

Optional:
- category
- unit
- cost_price
- reorder_level

### Sales
Required:
- transaction_id
- transaction_date
- sku
- quantity
- unit_price
- net_amount

Optional:
- discount_amount
- tax_amount

net_amount is the final line amount recorded by the source POS system.
DAJIS preserves this value and does not infer tax or discount treatment.

### Inventory
Required:
- snapshot_date
- sku
- quantity_on_hand

Optional:
- reorder_level
- unit_cost

### Customer feedback
Required:
- feedback_id
- submitted_at
- rating
- review_text

Optional:
- channel

Customer names, email addresses, and phone numbers are not part of
the canonical feedback template.

## 3. Supported file formats

- CSV, encoded as UTF-8 or UTF-8 with BOM.
- XLSX, using the first worksheet.
- Legacy XLS is not supported in the initial release.
- Maximum file size: 20 MB.
- Maximum data rows: 100,000.
- Header names are normalized before schema matching.
- Dates use ISO 8601 formats.
- Monetary values use decimal arithmetic.

## 4. Import workflow

1. Authenticate the user and verify active business membership.
2. Check upload permission for the selected business.
3. Stream the file to private server-side storage.
4. Enforce file size, extension, content, and row-count limits.
5. Calculate a SHA-256 file fingerprint.
6. Parse the selected dataset type.
7. Validate required columns and every data row.
8. Store batch metadata and row-level issues.
9. Return a preview of up to 20 rows and validation totals.
10. Require explicit confirmation.
11. Revalidate the stored file before import.
12. Write all normalized records in one database transaction.
13. Mark the batch imported and remove the temporary source file.
14. Preserve import history and validation metadata.

An import containing invalid rows cannot be confirmed. The initial
release uses all-or-nothing imports and does not silently skip rows.

## 5. Database tables

### import_batches
Stores business ID, uploader ID, dataset type, source filename,
private storage key, file size, SHA-256 fingerprint, status,
row counts, and timestamps.

### import_issues
Stores batch ID, source row number, column name, error code,
and a human-readable validation message. Raw cell values are not
persisted in error records.

### products
Stores business-specific SKU, product name, category, unit,
selling price, cost price, reorder level, and import provenance.
SKU is unique within a business.

### sales_line_items
Stores business ID, import batch ID, source row number,
transaction ID, transaction timestamp, SKU, quantity,
unit price, discount amount, tax amount, and recorded net amount.

### inventory_snapshots
Stores business ID, import batch ID, snapshot date, SKU,
quantity on hand, reorder level, and unit cost.
A SKU can have one snapshot per business per date.

### customer_feedback
Stores business ID, import batch ID, feedback ID, submission
timestamp, rating, review text, and channel.
Feedback ID is unique within a business.

All business data tables include business-level ownership and
foreign-key relationships.

## 6. Import API

POST /api/v1/businesses/{business_id}/imports
- Multipart upload and dataset type.
- Returns batch ID, preview, validation counts, and issues.

POST /api/v1/businesses/{business_id}/imports/{batch_id}/confirm
- Revalidates the file.
- Imports only when all rows are valid.
- Uses one transaction.

GET /api/v1/businesses/{business_id}/imports
- Returns import history.

GET /api/v1/businesses/{business_id}/imports/{batch_id}
- Returns batch metadata and validation report.

## 7. Permissions

- Owner: upload, confirm, and view import history.
- Manager: upload, confirm, and view import history.
- Analyst: upload, confirm, and view import history.
- Viewer: read-only access to import history.

Every endpoint verifies active membership in the requested business.
A batch ID is never sufficient authorization by itself.

## 8. File storage and security

- Store uploads outside the frontend public directory.
- Use server-generated storage names; never trust a client path.
- Do not expose the private storage path through API responses.
- Enforce file size and row limits while reading.
- Do not trust MIME type alone.
- Keep uploaded files only until successful import or an explicitly
  defined failed-upload retention period.
- Delete source files after successful import.
- Retain file fingerprint and import metadata.
- Never store raw cell values in validation error records.
- Use parameterized database operations and business-scoped queries.
- Do not log passwords, cookies, tokens, or raw uploaded contents.

## 9. Backend module layout

backend/app/api/routes/imports.py
backend/app/schemas/imports.py
backend/app/services/ingestion/file_storage.py
backend/app/services/ingestion/parsers.py
backend/app/services/ingestion/validators.py
backend/app/services/ingestion/importer.py
backend/app/db/models/import_batch.py
backend/app/db/models/import_issue.py
backend/app/db/models/product.py
backend/app/db/models/sales_line_item.py
backend/app/db/models/inventory_snapshot.py
backend/app/db/models/customer_feedback.py

## 10. Reliability and data integrity

- Store monetary and quantity values using decimal database types.
- Use database constraints for business-scoped uniqueness.
- Detect exact duplicate source files using SHA-256.
- Revalidate files during confirmation.
- Commit all rows atomically.
- Preserve source row numbers for traceability.
- Record import provenance on normalized records.
- Do not silently overwrite sales or historical inventory records.
- Product catalogue updates must follow explicit SKU-based upsert rules.
- Treat partial overlapping sales-file detection as a later enhancement.

## 11. Testing requirements

Test:
- CSV and XLSX parsing.
- Invalid extensions and oversized files.
- Missing columns and malformed rows.
- Empty files and row limits.
- Duplicate file detection.
- Cross-business access attempts.
- Owner, manager, analyst, and viewer permissions.
- Preview without importing records.
- Atomic import rollback.
- Import history and source-file cleanup.
- Database uniqueness constraints.
