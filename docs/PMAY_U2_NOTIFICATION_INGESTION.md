# PMAY-U 2.0 Subsequent Town Notification Ingestion

## Service
Implemented in `backend/app/services/town_notifications.py`:
- `TownNotificationRecord`: Captures `town_name`, `state_code`, `notification_number`, `notification_date`, `source_url`, and optional `census_code` / `lgd_code`.
- `ingest_town_notifications`: Validates records, computes deterministic SHA-256 provenance, persists a `GeographicDatasetVersionRecord` with `dataset_classification="subsequent_town_notification"` and `source_verification_status="unverified"`, and stores normalized `GeographicRecordModel` rows.

## Safety
- Imported notifications remain `unverified` with `coverage_complete=False` until explicitly approved through the authenticated governance workflow.
