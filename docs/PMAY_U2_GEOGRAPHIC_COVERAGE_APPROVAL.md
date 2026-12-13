# PMAY-U 2.0 Geographic Coverage Approval

## Governance Service
Implemented in `backend/app/services/geography_governance.py` (`decide_geographic_coverage`) and exposed via `POST /api/v1/policy-review/geography-versions/{dataset_version_id}/coverage-approval`.

## Authorization & Fail-Closed Controls
- Only authenticated `POLICY_APPROVER` or `POLICY_ADMIN` principals can approve or revoke `coverage_complete` and `includes_subsequent_notifications` on a `GeographicDatasetVersionRecord`.
- Approval requires an explicit non-empty `rationale`.
- Unauthenticated requests, `POLICY_AUTHOR`, and `POLICY_REVIEWER` roles are rejected.
- Every approval/revocation decision is recorded in the policy review audit log.
