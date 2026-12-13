"""Provider-independent OIDC/JWT resource-server adapter for reviewer authentication."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import threading
import time
from typing import Any, Callable
from urllib.parse import urlsplit

from fastapi import Request
import httpx
import jwt
from jwt import PyJWK

from app.core.config import Settings
from app.core.reviewer_auth import (
    DenyByDefaultIdentityProvider,
    ReviewerIdentityProvider,
    ReviewerPrincipal,
    ReviewerRole,
)


HttpGetFn = Callable[[str, float], tuple[int, dict[str, str], bytes]]


def _default_http_get(url: str, timeout: float) -> tuple[int, dict[str, str], bytes]:
    with httpx.Client(timeout=timeout, follow_redirects=False) as client:
        resp = client.get(url, headers={"Accept": "application/json"})
        return resp.status_code, dict(resp.headers), resp.content


def _validate_https_endpoint(url: str, *, expected_host: str | None = None) -> str:
    parsed = urlsplit(url.strip())
    if parsed.scheme.lower() != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Untrusted non-HTTPS OIDC endpoint")
    if expected_host is not None and parsed.hostname.lower() != expected_host.lower():
        raise ValueError("OIDC JWKS endpoint host does not match configured issuer host")
    return url.strip()


class JwksCache:
    """Thread-safe, bounded-TTL JWKS key cache with discovery verification."""

    def __init__(
        self,
        *,
        issuer_url: str,
        jwks_uri: str | None = None,
        ttl_seconds: int = 300,
        min_refresh_interval_seconds: float = 10.0,
        timeout_seconds: float = 5.0,
        max_response_bytes: int = 1024 * 1024,
        http_get: HttpGetFn | None = None,
        monotonic_fn: Callable[[], float] | None = None,
    ) -> None:
        self.issuer_url = _validate_https_endpoint(issuer_url).rstrip("/")
        self.issuer_host = urlsplit(self.issuer_url).hostname or ""
        self.configured_jwks_uri = (
            _validate_https_endpoint(jwks_uri) if jwks_uri is not None else None
        )
        self.ttl_seconds = ttl_seconds
        self.min_refresh_interval_seconds = min_refresh_interval_seconds
        self.timeout_seconds = timeout_seconds
        self.max_response_bytes = max_response_bytes
        self._http_get = http_get or _default_http_get
        self._monotonic = monotonic_fn or time.monotonic
        self._lock = threading.Lock()
        self._keys_by_kid: dict[str, Any] = {}
        self._expires_at: float = 0.0
        self._last_refresh_at: float = float("-inf")

    def _fetch_json(self, url: str) -> dict[str, Any]:
        status_code, _, body = self._http_get(url, self.timeout_seconds)
        if status_code != 200:
            raise ValueError(f"OIDC metadata/JWKS HTTP {status_code}")
        if len(body) > self.max_response_bytes:
            raise ValueError("OIDC metadata/JWKS response exceeds size limit")
        data = json.loads(body.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("OIDC metadata/JWKS payload must be a JSON object")
        return data

    def _refresh_locked(self) -> None:
        jwks_uri = self.configured_jwks_uri
        if jwks_uri is None:
            discovery_url = f"{self.issuer_url}/.well-known/openid-configuration"
            metadata = self._fetch_json(discovery_url)
            discovered_issuer = str(metadata.get("issuer", "")).rstrip("/")
            if discovered_issuer != self.issuer_url:
                raise ValueError("OIDC discovery issuer mismatch")
            raw_jwks_uri = metadata.get("jwks_uri")
            if not isinstance(raw_jwks_uri, str) or not raw_jwks_uri:
                raise ValueError("OIDC discovery missing jwks_uri")
            jwks_uri = _validate_https_endpoint(raw_jwks_uri, expected_host=self.issuer_host)

        jwks_payload = self._fetch_json(jwks_uri)
        raw_keys = jwks_payload.get("keys")
        if not isinstance(raw_keys, list) or not raw_keys:
            raise ValueError("JWKS contains no keys")

        parsed_keys: dict[str, Any] = {}
        for jwk_dict in raw_keys:
            if not isinstance(jwk_dict, dict):
                continue
            kid = jwk_dict.get("kid")
            if not isinstance(kid, str) or not kid.strip():
                continue
            if jwk_dict.get("use") not in (None, "sig"):
                continue
            parsed_keys[kid] = PyJWK.from_dict(jwk_dict).key

        if not parsed_keys:
            raise ValueError("JWKS contains no usable signing keys")
        self._keys_by_kid = parsed_keys
        now = self._monotonic()
        self._last_refresh_at = now
        self._expires_at = now + self.ttl_seconds

    def get_signing_key(self, kid: str) -> Any:
        now = self._monotonic()
        with self._lock:
            expired = now >= self._expires_at
            unknown_kid = kid not in self._keys_by_kid
            cooldown_elapsed = (now - self._last_refresh_at) >= self.min_refresh_interval_seconds
            if expired or (unknown_kid and cooldown_elapsed):
                self._refresh_locked()
            key = self._keys_by_kid.get(kid)
            if key is None:
                raise ValueError("Unknown JWT kid")
            return key


class OidcJwtIdentityProvider:
    """Verifies OIDC JWT access tokens and maps trusted claims to ReviewerPrincipal."""

    def __init__(
        self,
        *,
        issuer_url: str,
        audience: str,
        jwks_cache: JwksCache,
        allowed_algorithms: list[str],
        required_scopes: list[str] | None = None,
        role_claim: str = "roles",
        scope_claim: str = "scope",
        role_mapping: dict[str, str] | None = None,
        subject_scopes: dict[str, list[str]] | None = None,
        clock_skew_seconds: int = 60,
        require_access_token_typ: bool = True,
        allowed_token_types: list[str] | None = None,
    ) -> None:
        self.issuer_url = issuer_url.rstrip("/")
        self.audience = audience
        self.jwks_cache = jwks_cache
        self.allowed_algorithms = list(allowed_algorithms)
        self.required_scopes = set(required_scopes or [])
        self.role_claim = role_claim
        self.scope_claim = scope_claim
        self.role_mapping = dict(role_mapping or {})
        self.subject_scopes = {k: frozenset(v) for k, v in (subject_scopes or {}).items()}
        self.clock_skew_seconds = clock_skew_seconds
        self.require_access_token_typ = require_access_token_typ
        self.allowed_token_types = {
            t.lower() for t in (allowed_token_types or ["at+jwt", "application/at+jwt"])
        }

    def verify_bearer_token(self, token: str, *, request_id: str | None = None) -> ReviewerPrincipal:
        header = jwt.get_unverified_header(token)
        # Never allow embedded or remote key references in JWT headers.
        if any(forbidden in header for forbidden in ("jku", "x5u", "jwk", "x5c")):
            raise ValueError("Forbidden key header parameter in JWT")
        alg = header.get("alg")
        if not isinstance(alg, str) or alg not in self.allowed_algorithms:
            raise ValueError("Unsupported JWT algorithm")
        kid = header.get("kid")
        if not isinstance(kid, str) or not kid.strip():
            raise ValueError("Missing JWT kid")

        typ = header.get("typ")
        if self.require_access_token_typ:
            if not isinstance(typ, str) or typ.lower() not in self.allowed_token_types:
                raise ValueError("Invalid access token typ profile")

        signing_key = self.jwks_cache.get_signing_key(kid)
        claims = jwt.decode(
            token,
            key=signing_key,
            algorithms=self.allowed_algorithms,
            audience=self.audience,
            issuer=self.issuer_url,
            leeway=self.clock_skew_seconds,
            options={
                "require": ["exp", "iat", "sub", "iss", "aud"],
                "verify_exp": True,
                "verify_nbf": True,
                "verify_iat": True,
                "verify_iss": True,
                "verify_aud": True,
            },
        )

        # Reject ID-token substitution attempts.
        if claims.get("token_use") == "id" or "nonce" in claims or "at_hash" in claims:
            raise ValueError("ID tokens cannot be used as API bearer access tokens")

        sub = claims.get("sub")
        if not isinstance(sub, str) or not sub.strip():
            raise ValueError("JWT subject claim must be non-empty")

        raw_scopes = claims.get(self.scope_claim)
        if raw_scopes is None and "scp" in claims:
            raw_scopes = claims.get("scp")
        if isinstance(raw_scopes, str):
            token_scopes = {s for s in raw_scopes.split() if s}
        elif isinstance(raw_scopes, list):
            token_scopes = {str(s) for s in raw_scopes if isinstance(s, str) and s}
        else:
            token_scopes = set()

        if not self.required_scopes.issubset(token_scopes):
            raise ValueError("Token lacks required API scopes")

        raw_roles = claims.get(self.role_claim, [])
        if isinstance(raw_roles, str):
            raw_roles = [raw_roles]
        if not isinstance(raw_roles, list):
            raw_roles = []
        mapped_roles: set[ReviewerRole] = set()
        for r in raw_roles:
            if isinstance(r, str) and r in self.role_mapping:
                mapped_roles.add(ReviewerRole(self.role_mapping[r]))

        subject_key = f"{self.issuer_url}|{sub}"
        allowed_scopes = self.subject_scopes.get(subject_key) or self.subject_scopes.get(sub) or frozenset()

        return ReviewerPrincipal(
            subject_id=sub,
            issuer=self.issuer_url,
            roles=frozenset(mapped_roles),
            allowed_scopes=allowed_scopes,
            authenticated_at=datetime.now(timezone.utc),
            request_id=request_id,
            is_test_identity=False,
        )

    def resolve_principal(self, request: Request) -> ReviewerPrincipal | None:
        auth_header = request.headers.get("Authorization")
        if not auth_header:
            return None
        parts = auth_header.split(" ", 1)
        if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
            return None
        token = parts[1].strip()
        req_id = getattr(request.state, "request_id", None)
        try:
            return self.verify_bearer_token(token, request_id=req_id)
        except Exception:
            # Fail closed without leaking token/key internals.
            return None


def build_reviewer_identity_provider(settings: Settings) -> ReviewerIdentityProvider:
    if not settings.oidc_issuer_url or not settings.oidc_audience:
        return DenyByDefaultIdentityProvider()
    cache = JwksCache(
        issuer_url=settings.oidc_issuer_url,
        jwks_uri=settings.oidc_jwks_uri,
        ttl_seconds=settings.oidc_jwks_cache_ttl_seconds,
        timeout_seconds=settings.oidc_http_timeout_seconds,
        max_response_bytes=settings.oidc_max_response_bytes,
    )
    return OidcJwtIdentityProvider(
        issuer_url=settings.oidc_issuer_url,
        audience=settings.oidc_audience,
        jwks_cache=cache,
        allowed_algorithms=settings.oidc_allowed_algorithms,
        required_scopes=settings.oidc_required_scopes,
        role_claim=settings.oidc_role_claim,
        scope_claim=settings.oidc_scope_claim,
        role_mapping=settings.oidc_role_mapping,
        subject_scopes=settings.oidc_subject_scopes,
        clock_skew_seconds=settings.oidc_clock_skew_seconds,
        require_access_token_typ=settings.oidc_require_access_token_typ,
        allowed_token_types=settings.oidc_allowed_token_types,
    )
