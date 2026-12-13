# PMAY-U 2.0 Geographic Data Ingestion Guide

## Supported Official Inputs
1. **PMAY Statutory Towns Excel** (`6304713ba163b-Statutory%20Town-01.08.2022.xlsx`, sheet `'Sheet1 (3)'`, 4,502 rows: 1 header + 4,501 data rows).
2. **PMAY Planning & Development Areas Excel** (`62c5502d021c9-Planning%20Areas_.xlsx`, sheet `'Sheet1 (2)'`, 18,776 rows: 1 header + 18,775 data rows).
3. **Subsequent Notifications** (`PmayDatasetKind.SUBSEQUENT_NOTIFICATIONS`) for towns notified after `2022-08-01`.
4. **LGD ULB Directory** (`ingest_lgd_ulb_rows`) as supporting administrative identity only.

## Ingestion Rules
- Excel files are preferred over PDFs because PDF tables span 61–196 pages with wrapped headers.
- Every ingestion computes the file's SHA-256 `source_digest` and skips duplicate ingestion idempotently if `(source_id, source_digest)` already exists.
- Updating a dataset increments `data_version` and appends a new `DatasetVersionEntry` without overwriting prior versions.
- Rows missing `state_code`, `district_code`, or `census_code` are preserved with `classification = "unresolved_location"` and `verification_status = "unresolved"`.
- Database imports (`ingest_pmay_xlsx_to_db`, `ingest_pmay_rows_to_db`) execute atomically within a SQLAlchemy transaction; empty or malformed workbooks fail before writing any partial dataset version, and concurrent duplicate digests are handled idempotently via `IntegrityError` recovery.
- Newly imported dataset versions default to `source_verification_status = "unverified"` and are never automatically marked verified or authoritative.
- Raw PDF/Excel binaries are not stored in SQLite; only `source_url`, `source_sha256`, `import_summary`, and normalized/raw row JSON are persisted.
- Controlled CLI administration is available via `python -m app.cli.geography_admin` (see [GEOGRAPHIC_DATA_ADMIN_CLI.md](file:///Users/aryan/Projects/SurakshaSetu/docs/GEOGRAPHIC_DATA_ADMIN_CLI.md)).
