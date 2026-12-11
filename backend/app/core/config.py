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

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
