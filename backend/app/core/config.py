from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables or a local .env file."""

    app_name: str = "SurakshaSetu Backend"
    service_name: str = "surakshasetu-backend"
    app_version: str = "0.1.0"
    environment: str = "development"
    api_v1_prefix: str = "/api/v1"
    database_url: str = Field(
        default_factory=lambda: f"sqlite:///{(Path(__file__).resolve().parents[2] / 'surakshaSetu.db').as_posix()}"
    )
    cors_allowed_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ]
    )
    eligibility_api_enabled: bool = False
    eligibility_max_source_age_days: int | None = Field(default=None, ge=1)
    eligibility_missing_effective_date_policy: Literal["unknown", "unbounded"] | None = None
    eligibility_evaluation_timezone: str = "Asia/Kolkata"
    eligibility_policy_reviewers: list[str] = Field(default_factory=list)
    scheme_search_cursor_secret: SecretStr | None = None
    oidc_issuer_url: str | None = None
    oidc_audience: str | None = None
    oidc_jwks_uri: str | None = None
    oidc_allowed_algorithms: list[str] = Field(default_factory=lambda: ["RS256", "ES256"])
    oidc_required_scopes: list[str] = Field(default_factory=list)
    oidc_role_claim: str = "roles"
    oidc_scope_claim: str = "scope"
    oidc_role_mapping: dict[str, str] = Field(default_factory=dict)
    oidc_subject_scopes: dict[str, list[str]] = Field(default_factory=dict)
    oidc_clock_skew_seconds: int = Field(default=60, ge=0, le=300)
    oidc_jwks_cache_ttl_seconds: int = Field(default=300, ge=10, le=86400)
    oidc_require_access_token_typ: bool = True
    oidc_allowed_token_types: list[str] = Field(default_factory=lambda: ["at+jwt", "application/at+jwt"])
    oidc_http_timeout_seconds: float = Field(default=5.0, gt=0.0, le=30.0)
    oidc_max_response_bytes: int = Field(default=1024 * 1024, ge=1024)

    @field_validator("oidc_issuer_url", "oidc_jwks_uri")
    @classmethod
    def validate_oidc_https_urls(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().rstrip("/")
        parsed = urlsplit(cleaned)
        if parsed.scheme.lower() != "https" or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("OIDC issuer and JWKS URLs must be HTTPS URLs without credentials")
        return cleaned

    @field_validator("oidc_allowed_algorithms")
    @classmethod
    def validate_oidc_algorithms(cls, algorithms: list[str]) -> list[str]:
        allowed = {"RS256", "RS384", "RS512", "PS256", "PS384", "PS512", "ES256", "ES384", "ES512", "EdDSA"}
        if not algorithms or any(alg not in allowed for alg in algorithms):
            raise ValueError("oidc_allowed_algorithms must contain only asymmetric signing algorithms")
        return list(dict.fromkeys(algorithms))

    @field_validator("cors_allowed_origins")
    @classmethod
    def validate_cors_allowed_origins(cls, origins: list[str]) -> list[str]:
        normalized: list[str] = []
        for origin in origins:
            value = origin.strip()
            parsed = urlsplit(value)
            if (
                value == "*"
                or parsed.scheme not in {"http", "https"}
                or not parsed.hostname
                or parsed.username
                or parsed.password
                or parsed.path not in {"", "/"}
                or parsed.query
                or parsed.fragment
            ):
                raise ValueError("CORS origins must be explicit HTTP(S) origins without paths")
            normalized.append(f"{parsed.scheme.lower()}://{parsed.netloc.lower()}")
        return list(dict.fromkeys(normalized))

    @field_validator("eligibility_evaluation_timezone")
    @classmethod
    def validate_eligibility_evaluation_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ValueError, ZoneInfoNotFoundError) as error:
            raise ValueError("eligibility_evaluation_timezone must be a valid IANA timezone") from error
        return value

    @field_validator("eligibility_policy_reviewers")
    @classmethod
    def validate_eligibility_policy_reviewers(cls, reviewers: list[str]) -> list[str]:
        normalized = [reviewer.strip() for reviewer in reviewers]
        if any(not reviewer for reviewer in normalized) or len(normalized) != len(set(normalized)):
            raise ValueError("eligibility_policy_reviewers must be unique non-empty reviewer IDs")
        return normalized

    @field_validator("scheme_search_cursor_secret")
    @classmethod
    def validate_scheme_search_cursor_secret(cls, value: SecretStr | None) -> SecretStr | None:
        if value is not None and len(value.get_secret_value().encode("utf-8")) < 32:
            raise ValueError("scheme_search_cursor_secret must contain at least 32 bytes")
        return value

    ai_reasoning_service_url: str | None = None
    rag_service_url: str | None = None
    language_service_url: str | None = None
    ai_reasoning_timeout_seconds: float = Field(default=10.0, gt=0.0, le=60.0)
    rag_timeout_seconds: float = Field(default=5.0, gt=0.0, le=60.0)
    language_service_timeout_seconds: float = Field(default=10.0, gt=0.0, le=60.0)
    research_mode: bool = False

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
