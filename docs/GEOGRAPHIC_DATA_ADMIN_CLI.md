# Geographic Data Administration CLI (`app.cli.geography_admin`)

## Commands
```bash
cd backend && PYTHONPATH=. .venv/bin/python -m app.cli.geography_admin <command> [options]
```

1. `validate` (dry-run): validates file path, size (<= 50 MiB), recalculated SHA-256, columns, and rows without DB writes.
2. `import --apply`: atomically ingests `statutory_towns`, `planning_areas`, `subsequent_notifications`, or `lgd_ulb` workbooks into `pmay_dataset_versions` / `pmay_geographic_records` (idempotent on identical SHA-256; increments `data_version` on new SHA-256; leaves `source_verification_status = "unverified"`).
3. `list-versions`: lists latest dataset versions per `source_id`.
4. `inspect-version --source-id <id> --version <n>`: prints metadata and `import_summary`.
5. `compare-versions --source-id <id> --v1 <n1> --v2 <n2>`: shows added/removed `record_key`s.
6. `rejected-rows --source-id <id> --version <n>`: lists `validation_errors` and `unresolved`/`conflicting` records.
7. `lookup --source-id <id> --version <n> [--census-code ...]`: runs `lookup_pmay_geography_from_db` against a specific version.
