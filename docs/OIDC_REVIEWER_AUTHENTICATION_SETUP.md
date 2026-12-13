# OIDC Reviewer Authentication Setup

## Overview
SurakshaSetu's backend acts as an **OIDC/OAuth 2.0 Resource Server** ([oidc_auth.py](file:///Users/aryan/Projects/SurakshaSetu/backend/app/core/oidc_auth.py)) that verifies incoming `Authorization: Bearer <JWT>` access tokens. When OIDC settings are absent, it defaults to `DenyByDefaultIdentityProvider` (`401 Unauthorized`).

## Placeholder Environment Configuration
Configure via environment variables (never commit real secrets or tenant URLs):

```text
OIDC_ISSUER_URL=https://<your-idp-host>/<tenant-path>
OIDC_AUDIENCE=surakshasetu-policy-api
OIDC_JWKS_URI=https://<your-idp-host>/<tenant-path>/jwks.json   # optional; auto-discovered if omitted
OIDC_ALLOWED_ALGORITHMS=["RS256","ES256"]
OIDC_REQUIRED_SCOPES=["policy:review"]
OIDC_ROLE_CLAIM=roles
OIDC_SCOPE_CLAIM=scope
OIDC_ROLE_MAPPING={"idp_policy_author":"policy_author","idp_policy_reviewer":"policy_reviewer","idp_policy_approver":"policy_approver","idp_policy_admin":"policy_admin","idp_auditor":"read_only_auditor"}
OIDC_SUBJECT_SCOPES={"https://<your-idp-host>/<tenant-path>|<sub>":["scheme_wide","blc"]}
OIDC_CLOCK_SKEW_SECONDS=60
OIDC_JWKS_CACHE_TTL_SECONDS=300
OIDC_REQUIRE_ACCESS_TOKEN_TYP=true
```

## Limitations & Frontend Integration
- **Opaque access tokens are not supported**: tokens must be signed JWTs (`at+jwt` / `application/at+jwt`).
- **Frontend**: obtains an access token via Authorization Code + PKCE from the chosen IdP and sends `Authorization: Bearer <access_token>`.
- **External dependency**: A production IdP tenant must be registered and configured before reviewer endpoints can accept live traffic.
