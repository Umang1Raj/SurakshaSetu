# PMAY-U 2.0 Geographic Data Architecture

**Date:** 2026-12-13
**Status:** Engineering foundation implemented (`unverified` data status; does not authorize PMAY eligibility rules).

## Components
1. **Schemas** ([geography.py](file:///Users/aryan/Projects/SurakshaSetu/backend/app/schemas/geography.py)):
   - `GeographicClassification`: distinguishes `census_2011_statutory_town`, `subsequently_notified_town`, `notified_planning_area`, `notified_development_area`, `industrial_development_authority`, `special_area_development_authority`, `urban_development_authority`, `lgd_ulb_identity`, and `unresolved_location`.
   - `GeographicSourceMetadata`: tracks `source_id`, `source_url`, `retrieved_at`, `published_at`, `effective_from`, `effective_until`, `data_version`, `source_digest` (SHA-256), `verification_status`, `last_checked_at`, `coverage_complete` (default `False`), and `includes_subsequent_notifications` (default `False`). Extraction completeness (all workbook rows parsed) is strictly separated from dataset/PMAY coverage completeness.
   - `NormalizedGeographicRecord`: retains normalized hierarchy codes/names alongside `raw_source_values` and `unresolved_reason`.
2. **Database Persistence & Migrations** ([geography_models.py](file:///Users/aryan/Projects/SurakshaSetu/backend/app/db/geography_models.py), [geography_repository.py](file:///Users/aryan/Projects/SurakshaSetu/backend/app/db/geography_repository.py), [0003_pmay_geography_persistence.py](file:///Users/aryan/Projects/SurakshaSetu/backend/alembic/versions/0003_pmay_geography_persistence.py)):
   - `pmay_dataset_versions` (`DatasetVersionORM`): durable versioned metadata with `UniqueConstraint("source_id", "data_version")` and `UniqueConstraint("source_id", "source_sha256")`.
   - `pmay_geographic_records` (`GeographicRecordORM`): FK to `pmay_dataset_versions` (`ON DELETE CASCADE`), indexed on `census_code`, `ulb_code`, `(state_code, district_code, locality_name)`, and `geographic_classification`.
3. **Ingestion** ([geography_ingestion.py](file:///Users/aryan/Projects/SurakshaSetu/backend/app/services/geography_ingestion.py)):
   - Supports both in-memory `GeographicDatasetStore` and transactional SQLAlchemy persistence (`ingest_pmay_xlsx_to_db`, `ingest_pmay_rows_to_db`, `ingest_lgd_ulb_rows_to_db`) with idempotent digest checks and historical version preservation.
4. **Deterministic Lookup** ([geography_lookup.py](file:///Users/aryan/Projects/SurakshaSetu/backend/app/services/geography_lookup.py)):
   - `lookup_pmay_geography` and `lookup_pmay_geography_from_db` (supporting `target_versions` for historical lookup): enforce freshness, completeness, and provenance separation; return `MATCHED`, `NOT_MATCHED`, or `UNKNOWN` with `source_versions`, `source_digests`, `source_verification_statuses`, and `authoritative_eligibility_decision=False`.
