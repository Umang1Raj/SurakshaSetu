# Policy Reviewer Identity & Authorization Architecture

## Overview
SurakshaSetu has **no external identity provider configured yet**. Instead of trusting client-supplied reviewer names, [reviewer_auth.py](file:///Users/aryan/Projects/SurakshaSetu/backend/app/core/reviewer_auth.py) implements a **provider-independent, deny-by-default** authentication boundary (`DenyByDefaultIdentityProvider`).

## Principal Model (`ReviewerPrincipal`)
- `subject_id`: Stable server-verified user/subject identifier.
- `issuer`: Trusted authentication issuer URL/name.
- `roles`: `frozenset[ReviewerRole]` (`policy_author`, `policy_reviewer`, `policy_approver`, `policy_admin`, `read_only_auditor`).
- `allowed_scopes`: `frozenset[str]` (`scheme_wide`, `blc`, `ahp`, `arh`, `iss`, or `*`).
- `authenticated_at`: Aware authentication timestamp.
- `request_id`: Attached from `X-Request-ID` middleware for audit correlation.
- `is_test_identity`: Explicitly blocked (`403 Forbidden`) whenever `settings.environment != "test"`.

## Role & Separation-of-Duties Matrix
| Operation | Allowed Roles | Additional Safeguards |
|---|---|---|
| Submit policy inventory | `policy_author`, `policy_admin` | Scope check; zero unresolved mandatory criteria |
| Assign reviewer | `policy_admin`, `policy_reviewer` | Author cannot be assigned as reviewer |
| Record review decision | `policy_reviewer` | Author cannot review own submission; scope check |
| Approve / Reject | `policy_approver` | Author and positive reviewer cannot self-approve |
| Attest policy | `policy_approver`, `policy_admin` | Requires `APPROVED` state + live digest re-verification |
| Read audit history | `read_only_auditor`, `policy_admin`, `policy_approver` | Append-only; no edit/delete endpoints |

## Production Integration Requirement
An OIDC/JWT resource-server adapter ([oidc_auth.py](file:///Users/aryan/Projects/SurakshaSetu/backend/app/core/oidc_auth.py)) is now implemented and wired into [main.py](file:///Users/aryan/Projects/SurakshaSetu/backend/app/main.py). See [OIDC_REVIEWER_AUTHENTICATION_SETUP.md](file:///Users/aryan/Projects/SurakshaSetu/docs/OIDC_REVIEWER_AUTHENTICATION_SETUP.md) for configuring `OIDC_ISSUER_URL`, `OIDC_AUDIENCE`, and `OIDC_ROLE_MAPPING` with a production IdP.
