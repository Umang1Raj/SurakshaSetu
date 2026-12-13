"""Comprehensive OIDC/JWT & JWKS security tests using ephemeral local signing keys."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json

from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
import jwt
from jwt.algorithms import RSAAlgorithm
import pytest

from app.core.config import Settings
from app.core.oidc_auth import JwksCache, OidcJwtIdentityProvider, build_reviewer_identity_provider
from app.core.reviewer_auth import DenyByDefaultIdentityProvider, ReviewerPrincipal, ReviewerRole
from app.main import create_app


ISSUER = "https://idp.example.gov.in"
AUDIENCE = "surakshasetu-policy-api"


def _gen_rsa_jwk(kid: str) -> tuple[rsa.RSAPrivateKey, dict]:
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub_jwk = json.loads(RSAAlgorithm.to_jwk(priv.public_key()))
    pub_jwk["kid"] = kid
    pub_jwk["use"] = "sig"
    pub_jwk["alg"] = "RS256"
    return priv, pub_jwk


def _make_token(
    priv_key,
    *,
    kid: str = "key-1",
    alg: str = "RS256",
    typ: str | None = "at+jwt",
    iss: str = ISSUER,
    aud: str = AUDIENCE,
    sub: str | None = "user-123",
    exp_delta: timedelta = timedelta(minutes=10),
    nbf_delta: timedelta | None = None,
    scope: str = "policy:review policy:read",
    roles: list[str] | None = None,
    extra_claims: dict | None = None,
    extra_headers: dict | None = None,
) -> str:
    now = datetime.now(timezone.utc)
    payload: dict = {
        "iss": iss,
        "aud": aud,
        "iat": int(now.timestamp()),
        "exp": int((now + exp_delta).timestamp()),
        "scope": scope,
        "roles": roles if roles is not None else ["idp_reviewer"],
    }
    if sub is not None:
        payload["sub"] = sub
    if nbf_delta is not None:
        payload["nbf"] = int((now + nbf_delta).timestamp())
    if extra_claims:
        payload.update(extra_claims)
    headers = {"kid": kid}
    if typ is not None:
        headers["typ"] = typ
    if extra_headers:
        headers.update(extra_headers)
    return jwt.encode(payload, priv_key, algorithm=alg, headers=headers)


def _make_provider(
    keys: list[dict],
    *,
    discovery_issuer: str = ISSUER,
    jwks_uri: str = f"{ISSUER}/jwks.json",
    ttl_seconds: int = 300,
    monotonic_fn=None,
    http_error: int | None = None,
    calls_counter: list[str] | None = None,
) -> OidcJwtIdentityProvider:
    def fake_http_get(url: str, timeout: float):
        if calls_counter is not None:
            calls_counter.append(url)
        if http_error is not None:
            return http_error, {}, b"{}"
        if url.endswith("/.well-known/openid-configuration"):
            body = json.dumps({"issuer": discovery_issuer, "jwks_uri": jwks_uri}).encode()
            return 200, {}, body
        if url == jwks_uri:
            return 200, {}, json.dumps({"keys": keys}).encode()
        return 404, {}, b"{}"

    cache = JwksCache(
        issuer_url=ISSUER,
        ttl_seconds=ttl_seconds,
        http_get=fake_http_get,
        monotonic_fn=monotonic_fn,
    )
    return OidcJwtIdentityProvider(
        issuer_url=ISSUER,
        audience=AUDIENCE,
        jwks_cache=cache,
        allowed_algorithms=["RS256", "ES256"],
        required_scopes=["policy:review"],
        role_mapping={"idp_reviewer": "policy_reviewer", "idp_approver": "policy_approver"},
        subject_scopes={f"{ISSUER}|user-123": ["scheme_wide"]},
    )


def test_valid_signed_access_token_and_forged_role_filtering() -> None:
    priv, jwk = _gen_rsa_jwk("key-1")
    provider = _make_provider([jwk])
    token = _make_token(priv, roles=["idp_reviewer", "super_admin_forged"])
    principal = provider.verify_bearer_token(token, request_id="req-1")
    assert principal.subject_id == "user-123"
    assert principal.issuer == ISSUER
    assert principal.roles == frozenset({ReviewerRole.POLICY_REVIEWER})
    assert principal.allowed_scopes == frozenset({"scheme_wide"})
    assert principal.is_test_identity is False


def test_jwt_validation_rejects_all_attack_vectors() -> None:
    priv1, jwk1 = _gen_rsa_jwk("key-1")
    priv2, _ = _gen_rsa_jwk("key-2")
    provider = _make_provider([jwk1])

    # Invalid signature
    with pytest.raises(Exception):
        provider.verify_bearer_token(_make_token(priv2, kid="key-1"))
    # Expired token
    with pytest.raises(Exception):
        provider.verify_bearer_token(_make_token(priv1, exp_delta=timedelta(minutes=-5)))
    # Not-yet-valid token
    with pytest.raises(Exception):
        provider.verify_bearer_token(_make_token(priv1, nbf_delta=timedelta(minutes=5)))
    # Wrong issuer
    with pytest.raises(Exception):
        provider.verify_bearer_token(_make_token(priv1, iss="https://evil.example.com"))
    # Wrong audience
    with pytest.raises(Exception):
        provider.verify_bearer_token(_make_token(priv1, aud="other-api"))
    # Missing / empty subject
    with pytest.raises(Exception):
        provider.verify_bearer_token(_make_token(priv1, sub=None))
    with pytest.raises(Exception):
        provider.verify_bearer_token(_make_token(priv1, sub="   "))
    # Missing required scope
    with pytest.raises(Exception):
        provider.verify_bearer_token(_make_token(priv1, scope="openid profile"))
    # Incorrect token profile (typ)
    with pytest.raises(ValueError, match="typ profile"):
        provider.verify_bearer_token(_make_token(priv1, typ="JWT"))
    # ID-token substitution (nonce / token_use=id / at_hash)
    with pytest.raises(ValueError, match="ID tokens"):
        provider.verify_bearer_token(_make_token(priv1, extra_claims={"nonce": "abc"}))
    with pytest.raises(ValueError, match="ID tokens"):
        provider.verify_bearer_token(_make_token(priv1, extra_claims={"token_use": "id"}))
    # Unsupported algorithm & forbidden header params
    with pytest.raises(ValueError, match="Unsupported JWT algorithm"):
        provider.verify_bearer_token(jwt.encode({"sub": "u"}, "test-only-hmac-key-at-least-32-bytes-long!", algorithm="HS256", headers={"kid": "key-1", "typ": "at+jwt"}))
    with pytest.raises(ValueError, match="Forbidden key header"):
        provider.verify_bearer_token(_make_token(priv1, extra_headers={"jku": "https://evil.example.com/jwks.json"}))
    # Unknown kid
    with pytest.raises(ValueError, match="Unknown JWT kid"):
        provider.verify_bearer_token(_make_token(priv1, kid="unknown-kid"))


def test_jwks_key_rotation_stale_cache_discovery_checks_and_concurrency() -> None:
    priv1, jwk1 = _gen_rsa_jwk("key-1")
    priv2, jwk2 = _gen_rsa_jwk("key-2")
    active_keys = [jwk1]
    now_clock = [100.0]
    calls: list[str] = []

    def fake_get(url: str, timeout: float):
        calls.append(url)
        if url.endswith("/.well-known/openid-configuration"):
            return 200, {}, json.dumps({"issuer": ISSUER, "jwks_uri": f"{ISSUER}/jwks.json"}).encode()
        return 200, {}, json.dumps({"keys": active_keys}).encode()

    cache = JwksCache(
        issuer_url=ISSUER,
        ttl_seconds=60,
        http_get=fake_get,
        monotonic_fn=lambda: now_clock[0],
    )
    provider = OidcJwtIdentityProvider(
        issuer_url=ISSUER,
        audience=AUDIENCE,
        jwks_cache=cache,
        allowed_algorithms=["RS256"],
    )

    assert provider.verify_bearer_token(_make_token(priv1, kid="key-1")).subject_id == "user-123"
    # Cached hit does not re-fetch
    assert provider.verify_bearer_token(_make_token(priv1, kid="key-1")).subject_id == "user-123"
    assert len(calls) == 2

    # Unknown kid within cooldown window must NOT trigger outbound JWKS refreshes
    for bad_kid in ("evil-1", "evil-2", "evil-3"):
        with pytest.raises(ValueError, match="Unknown JWT kid"):
            provider.verify_bearer_token(_make_token(priv2, kid=bad_kid))
    assert len(calls) == 2

    # Key rotation after cooldown window triggers refresh
    now_clock[0] += 15.0
    active_keys = [jwk1, jwk2]
    assert provider.verify_bearer_token(_make_token(priv2, kid="key-2")).subject_id == "user-123"
    assert len(calls) == 4

    # Stale cache TTL expiration triggers refresh
    now_clock[0] += 120.0
    assert provider.verify_bearer_token(_make_token(priv2, kid="key-2")).subject_id == "user-123"
    assert len(calls) == 6

    # Concurrent retrieval is thread-safe
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: provider.verify_bearer_token(_make_token(priv2, kid="key-2")).subject_id, range(8)))
    assert results == ["user-123"] * 8

    # Discovery issuer mismatch & untrusted jwks_uri host
    bad_iss = _make_provider([jwk1], discovery_issuer="https://wrong.example.com")
    with pytest.raises(ValueError, match="issuer mismatch"):
        bad_iss.verify_bearer_token(_make_token(priv1))

    bad_jwks = _make_provider([jwk1], jwks_uri="https://other-host.example.com/jwks.json")
    with pytest.raises(ValueError, match="does not match configured issuer host"):
        bad_jwks.verify_bearer_token(_make_token(priv1))

    # JWKS server unavailable
    unavailable = _make_provider([jwk1], http_error=503)
    with pytest.raises(ValueError, match="HTTP 503"):
        unavailable.verify_bearer_token(_make_token(priv1))


def test_missing_oidc_config_malformed_bearer_and_prod_test_identity_block() -> None:
    assert isinstance(build_reviewer_identity_provider(Settings(_env_file=None)), DenyByDefaultIdentityProvider)

    app = create_app(Settings(_env_file=None, environment="test"))
    priv, jwk = _gen_rsa_jwk("key-1")
    app.state.reviewer_identity_provider = _make_provider([jwk])
    client = TestClient(app)

    # Malformed bearer headers fail closed (401)
    assert client.get("/api/v1/admin/policy-review/audit-events", headers={"Authorization": "Basic abc"}).status_code == 401
    assert client.get("/api/v1/admin/policy-review/audit-events", headers={"Authorization": "Bearer "}).status_code == 401
    assert client.get("/api/v1/admin/policy-review/audit-events", headers={"Authorization": "Bearer not.a.jwt"}).status_code == 401

    # Valid OIDC token without auditor role returns 403
    tok = _make_token(priv, roles=["idp_reviewer"])
    assert client.get("/api/v1/admin/policy-review/audit-events", headers={"Authorization": f"Bearer {tok}"}).status_code == 403

    # Test identity blocked in production
    prod_app = create_app(Settings(_env_file=None, environment="production"))

    class TestIdProvider:
        def resolve_principal(self, request):
            return ReviewerPrincipal(
                subject_id="test",
                issuer="test",
                roles=frozenset({ReviewerRole.READ_ONLY_AUDITOR}),
                allowed_scopes=frozenset({"*"}),
                authenticated_at=datetime.now(timezone.utc),
                is_test_identity=True,
            )

    prod_app.state.reviewer_identity_provider = TestIdProvider()
    prod_client = TestClient(prod_app)
    assert prod_client.get("/api/v1/admin/policy-review/audit-events").status_code == 403
