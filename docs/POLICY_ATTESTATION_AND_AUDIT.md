# Policy Attestation & Append-Only Audit Logging

## Canonical Digest Binding
`attest_submission` recomputes and verifies:
- `criteria_digest`: SHA-256 of sorted canonical `PolicyCriterion` JSON.
- `source_digests`: Per-source SHA-256 of canonical `SourceRecord` JSON.
- `rule_digests`: Per-rule SHA-256 of canonical `EligibilityRuleRecord` JSON.
- `policy_digest`: SHA-256 of `{scheme_id, scope, policy_version, criteria_digest, source_digests, rule_digests}`.

Any change to a source, rule, or criterion after approval triggers `Digest mismatch` and blocks attestation. New attestations mark prior active attestations `is_active = False` with `invalidated_at` and `invalidation_reason` while preserving full history.

## Gate Enforcement
`DatabaseAttestationVerifier` ([attestation_verifier.py](file:///Users/aryan/Projects/SurakshaSetu/backend/app/services/attestation_verifier.py)) enforces active DB attestations and digest matching inside `evaluate_eligibility_with_gates` (see [ELIGIBILITY_ATTESTATION_GATE_INTEGRATION.md](file:///Users/aryan/Projects/SurakshaSetu/docs/ELIGIBILITY_ATTESTATION_GATE_INTEGRATION.md)).

## Append-Only Audit Log (`policy_audit_events`)
Every submission, reviewer assignment, review decision, approval, rejection, attestation, and invalidation appends a `PolicyAuditEventORM` row with `actor_subject_id`, `actor_issuer`, `action`, `entity_type`, `entity_id`, `previous_state`, `new_state`, `reason`, `digest`, `request_id`, `outcome`, and `occurred_at`. No update or delete API/repository methods exist.
*(Note: Standard SQLite/Postgres tables are not cryptographically immutable; production deployments requiring tamper-evidence should stream audit events to WORM/append-only external storage.)*
