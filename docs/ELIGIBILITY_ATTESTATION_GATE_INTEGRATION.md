# Eligibility Attestation & Gate Integration

Implemented in [attestation_verifier.py](file:///Users/aryan/Projects/SurakshaSetu/backend/app/services/attestation_verifier.py), [eligibility_gate.py](file:///Users/aryan/Projects/SurakshaSetu/backend/app/services/eligibility_gate.py), and [eligibility.py](file:///Users/aryan/Projects/SurakshaSetu/backend/app/api/routes/eligibility.py).

## How Attestation Enforcement Works
The eligibility API passes `DatabaseAttestationVerifier(session)` into `evaluate_eligibility_with_gates(..., attestation_verifier=verifier)`.

For every applicable `PolicyScope` (`scheme_wide` + requested `vertical`), `DatabaseAttestationVerifier.verify()` checks:
1. A single active, non-invalidated `PolicyAttestationORM` exists in DB for `(scheme_id, scope)`.
2. `att.policy_version == scope_inv.version` and `scope_inv.status == COMPLETE`.
3. Backing `PolicyReviewSubmissionORM` is in `ATTESTED` state, and `author != reviewer != approver`.
4. Recomputes `criteria_digest`, `source_digests`, `rule_digests`, and `policy_digest` and verifies exact match with the stored attestation.
5. Verifies all required sources are `VERIFIED` and all mapped rules are `REVIEWED`.

On any failure, `eligibility_gate.py` appends `POLICY_INVENTORY_ATTESTATION_INVALID` and fails closed (`outcome=UNKNOWN`, `gates_passed=False`, `authoritative=False`).

## Backward Compatibility
- Existing API test fixtures use `StaticTestAttestationVerifier(environment="test")`, which fails closed (`valid=False`) if invoked outside `environment == "test"`.
- Unattested schemes (including `SCH-IN-PMAYU2-0001.json`) always fail closed to `UNKNOWN` with `authoritative=False`.
