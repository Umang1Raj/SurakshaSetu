# PMAY-U 2.0 Vertical Readiness

## Service
Implemented in `backend/app/services/policy_readiness.py` (`assess_scheme_readiness`) and exposed via `GET /api/v1/policy-review/readiness/{scheme_id}` (authenticated reviewer endpoint).

## Readiness Criteria
A scheme (and its verticals: BLC, AHP, ARH, ISS) is assessed against:
- Complete `policy_inventory` with zero unresolved mandatory requirements.
- Verified official sources (`verification_status == "verified"`).
- Validated/attested policy state.

Until all criteria are satisfied, `ready_for_authoritative_eval` remains `False` and eligibility evaluations fail closed to `UNKNOWN` (`authoritative=False`).
