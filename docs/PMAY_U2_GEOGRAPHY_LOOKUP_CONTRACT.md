# PMAY-U 2.0 Geographic Lookup Contract

## Outcomes
- **`MATCHED`**: Single unambiguous match in an active, non-stale, complete PMAY coverage dataset.
- **`NOT_MATCHED`**: Only returned when `dataset_complete=True`, all datasets are fresh/valid, and the caller supplies explicit administrative codes (`census_code` or `state_code` + `district_code` + `locality_name`) with zero matches.
- **`UNKNOWN`**: Returned on missing/incomplete datasets, stale `last_checked_at`, PIN-code-only inputs, missing administrative codes, ambiguous name matches, or `unresolved`/`conflicting` source records.

## Eligibility-Gate Integration Boundary
- `GeographicLookupResult.authoritative_eligibility_decision` is always `False`.
- Every result (including `lookup_pmay_geography_from_db`, which supports `target_versions` for historical version retrieval) includes `source_versions`, `source_digests` (SHA-256), `source_verification_statuses`, and `source_last_checked` for full traceability.
- **API Integration Assessment**: Geographic lookup should remain an internal backend service until policy clarifications (`PMAY-ISS-01`–`PMAY-ISS-06`), post-2022 town notifications, and authenticated admin/ingestion controls are in place; no unauthenticated ingestion or public geography endpoint is exposed.
- Future approved `RULE-IN-PMAYU2-COMMON-002` rules must consume `GeographicLookupResult` only when:
  1. `outcome is LookupOutcome.MATCHED` -> `PASS` (subject to `verified` source status and policy gate).
  2. `outcome is LookupOutcome.NOT_MATCHED` -> `FAIL` (only when subsequent-notification coverage is also complete).
  3. `outcome is LookupOutcome.UNKNOWN` -> `UNKNOWN` (fail-closed).
- Applicant-provided `APPLICANT_SELF_DECLARED` or `APPLICANT_PIN_CODE` inputs must never be promoted to `officially_verified`.
