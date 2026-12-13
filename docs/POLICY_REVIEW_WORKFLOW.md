# Policy Review Workflow

Implemented in [policy_review_service.py](file:///Users/aryan/Projects/SurakshaSetu/backend/app/services/policy_review_service.py) and [policy_review.py](file:///Users/aryan/Projects/SurakshaSetu/backend/app/api/routes/policy_review.py), backed by migration `0004_policy_review_workflow`.

## Lifecycle States
`DRAFT` → `SUBMITTED_FOR_REVIEW` → `UNDER_REVIEW` → `APPROVED` → `ATTESTED`
- Branches from `UNDER_REVIEW`: `RETURNED_FOR_CHANGES`, `REJECTED`.
- Arbitrary state transitions and duplicate approvals are rejected.

## Pre-Submission Validation
`submit_policy_inventory` verifies:
1. Non-empty criteria for the target `PolicyScope`.
2. Zero `UNRESOLVED` mandatory eligibility criteria.
3. At least one `IMPLEMENTED` mandatory rule, all mapped rules `REVIEWED` and belonging to `scheme_id`.
4. All required sources `VERIFIED` and within `max_source_age`.

## PMAY-U 2.0 Boundary
`SCH-IN-PMAYU2-0001.json` remains `unverified` with an empty `policy_inventory` and cannot be submitted, attested, or evaluated as authoritative (enforced by `DatabaseAttestationVerifier` in [eligibility_gate.py](file:///Users/aryan/Projects/SurakshaSetu/backend/app/services/eligibility_gate.py)) until MoHUA clarifications (`PMAY-ISS-01`–`PMAY-ISS-05`), verified LGD/CSMC data sources, and human review are completed.
