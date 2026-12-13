"""Shared strict field types used by knowledge-base record models."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Annotated, Any
from urllib.parse import urlsplit

from enum import StrEnum

from pydantic import AfterValidator, BeforeValidator, BaseModel, ConfigDict, Field, StrictStr

RECORD_ID_RE = re.compile(r"[A-Z0-9][A-Z0-9._-]{2,63}")
GROUP_ID_RE = re.compile(r"[A-Z0-9][A-Z0-9._-]{1,63}")
CRITERION_ID_RE = re.compile(r"[a-z][a-z0-9_]{1,63}")
FIELD_RE = re.compile(r"[a-z][a-z0-9_.]{0,127}")
LANGUAGE_TAG_RE = re.compile(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
DATETIME_RE = re.compile(
    r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}"
    r"(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})"
)
URI_SCHEME_RE = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:")
PERCENT_ESCAPE_RE = re.compile(r"%(?![0-9A-Fa-f]{2})")
URI_CHARACTERS_RE = re.compile(r"[A-Za-z0-9\-._~:/?#\[\]@!$&'()*+,;=%]*")


class StrictModel(BaseModel):
    """Reject unknown keys; individual fields enforce contract-specific strictness."""

    # Primitive fields use StrictStr/StrictInt and explicit JSON-number validators.
    # Enum strings are parsed by Pydantic into their declared enum values.
    model_config = ConfigDict(extra="forbid")


class JurisdictionLevel(StrEnum):
    CENTRAL = "central"
    STATE = "state"
    UNION_TERRITORY = "union_territory"


class Jurisdiction(StrictModel):
    level: JurisdictionLevel
    name: Annotated[StrictStr, Field(min_length=1)]
    state_or_ut_code: StrictStr | None = None


def _matching_pattern(value: str, pattern: re.Pattern[str], label: str) -> str:
    if pattern.fullmatch(value) is None:
        raise ValueError(f"invalid {label}")
    return value


def _record_id(value: str) -> str:
    return _matching_pattern(value, RECORD_ID_RE, "record ID")


def _group_id(value: str) -> str:
    return _matching_pattern(value, GROUP_ID_RE, "group ID")


def _criterion_id(value: str) -> str:
    return _matching_pattern(value, CRITERION_ID_RE, "criterion ID")


def _field_name(value: str) -> str:
    return _matching_pattern(value, FIELD_RE, "applicant field")


def _language_tag(value: str) -> str:
    return _matching_pattern(value, LANGUAGE_TAG_RE, "language tag")


RecordId = Annotated[StrictStr, AfterValidator(_record_id)]
GroupId = Annotated[StrictStr, AfterValidator(_group_id)]
CriterionId = Annotated[StrictStr, AfterValidator(_criterion_id)]
ApplicantFieldName = Annotated[StrictStr, AfterValidator(_field_name)]
LanguageTag = Annotated[StrictStr, AfterValidator(_language_tag)]
def _non_empty(value: str) -> str:
    if len(value) == 0:
        raise ValueError("must not be empty")
    return value


NonEmptyString = Annotated[StrictStr, AfterValidator(_non_empty)]


def _unique_strings(values: list[str]) -> list[str]:
    if len(values) != len(set(values)):
        raise ValueError("duplicate values are not allowed")
    return values


def _require_non_empty(values: list[Any]) -> list[Any]:
    if not values:
        raise ValueError("must contain at least one item")
    return values


UniqueRecordIds = Annotated[list[RecordId], AfterValidator(_unique_strings)]
NonEmptyUniqueRecordIds = Annotated[
    list[RecordId], AfterValidator(_unique_strings), AfterValidator(_require_non_empty)
]


def _parse_date(value: Any) -> date:
    if isinstance(value, datetime):
        raise ValueError("date must not contain a time")
    if isinstance(value, date):
        return value
    if not isinstance(value, str) or DATE_RE.fullmatch(value) is None:
        raise ValueError("date must use YYYY-MM-DD format")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("invalid calendar date") from exc


def _parse_aware_datetime(value: Any) -> datetime:
    if isinstance(value, str):
        if DATETIME_RE.fullmatch(value) is None:
            raise ValueError("timestamp must be timezone-aware ISO 8601 date-time")
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("invalid date-time") from exc
    if not isinstance(value, datetime):
        raise ValueError("timestamp must be a date-time")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("timestamp must include a timezone")
    return value


def _validate_uri(value: str) -> str:
    if (
        URI_SCHEME_RE.match(value) is None
        or URI_CHARACTERS_RE.fullmatch(value) is None
        or any(character.isspace() or ord(character) < 0x20 for character in value)
        or PERCENT_ESCAPE_RE.search(value) is not None
    ):
        raise ValueError("must be an absolute URI")
    try:
        parsed = urlsplit(value)
        # Accessing port validates malformed and out-of-range port syntax.
        _ = parsed.port
    except ValueError as exc:
        raise ValueError("invalid URI") from exc
    if parsed.scheme.lower() in {"http", "https"} and not parsed.hostname:
        raise ValueError("HTTP(S) URI must include a host")
    return value


IsoDate = Annotated[date, BeforeValidator(_parse_date)]
AwareDateTime = Annotated[datetime, BeforeValidator(_parse_aware_datetime)]
UriString = Annotated[StrictStr, AfterValidator(_validate_uri)]
