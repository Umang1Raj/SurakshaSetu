# OIDC JWT Validation & JWKS Security

Implemented in [oidc_auth.py](file:///Users/aryan/Projects/SurakshaSetu/backend/app/core/oidc_auth.py) and [config.py](file:///Users/aryan/Projects/SurakshaSetu/backend/app/core/config.py).

## Security Controls
1. **Algorithm Allowlist**: Rejects `none` and symmetric `HS*` algorithms; permits only asymmetric algorithms (`RS256`–`RS512`, `PS256`–`PS512`, `ES256`–`ES512`, `EdDSA`).
2. **Header Sanitization**: Rejects JWTs containing `jku`, `x5u`, `jwk`, or `x5c` headers to prevent key-injection / SSRF attacks.
3. **Access-Token Profile vs. ID-Token Rejection**: Enforces `typ` (`at+jwt` / `application/at+jwt`) and rejects tokens carrying `token_use == "id"`, `nonce`, or `at_hash`.
4. **Claims Validation**: Enforces `exp`, `nbf`, `iat`, `iss`, `aud`, non-empty `sub`, and `oidc_required_scopes` with bounded clock skew (`<= 300s`).
5. **JWKS Discovery & Rotation**: Requires HTTPS without redirects, verifies `discovery.issuer == configured_issuer` and `jwks_uri` host match, caps response size (`1 MiB`) and timeout (`5s`), caches keys with thread-safe `threading.Lock`, and refreshes on TTL expiry or unknown `kid`.
6. **Test Identity Guard**: `ReviewerPrincipal.is_test_identity=True` is rejected (`403 Forbidden`) whenever `environment != "test"`.
