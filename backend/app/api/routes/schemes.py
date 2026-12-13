"""Read-only scheme search and detail endpoints."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
from contextlib import contextmanager
from typing import Any
from collections.abc import Iterator

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field, StrictInt, StrictStr
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.repositories import (
    MAX_PAGE_SIZE,
    EligibilityRuleRepository,
    SchemeRepository,
    SourceRepository,
)
from app.db.session import get_db_session
from app.schemas.knowledge_base import EligibilityRuleRecord, SchemeRecord, SourceRecord
from app.schemas.knowledge_base.common import RecordId
from app.schemas.scheme_discovery import (
    DiscoveryModel,
    JurisdictionResponse,
    SchemeDetailsResponse,
    SchemeSearchItem,
    SchemeSearchRequest,
    SchemeSearchResponse,
    SchemeSourceDetails,
    SchemeSourceReference,
    application_step_from_record,
    benefit_from_record,
    criterion_from_record,
)

router = APIRouter(prefix="/schemes", tags=["schemes"])
_CURSOR_HASH = re.compile(r"[0-9a-f]{64}")


class _CursorPayload(DiscoveryModel):
    version: StrictInt
    after: RecordId
    filters: StrictStr = Field(pattern=r"^[0-9a-f]{64}$")
    language: StrictStr
    limit: StrictInt = Field(ge=1, le=50)


class _SignedCursor(DiscoveryModel):
    payload: _CursorPayload
    signature: StrictStr = Field(pattern=r"^[0-9a-f]{64}$")


def _filter_digest(request: SchemeSearchRequest) -> str:
    jurisdiction: dict[str, Any] | None = None
    if request.jurisdiction is not None:
        jurisdiction = {
            "level": request.jurisdiction.level.value if request.jurisdiction.level else None,
            "name": request.jurisdiction.name.casefold() if request.jurisdiction.name else None,
            "state_or_ut_code": (
                request.jurisdiction.state_or_ut_code.casefold()
                if request.jurisdiction.state_or_ut_code
                else None
            ),
        }
    canonical_filters = {
        "query": request.query.casefold() if request.query else None,
        "jurisdiction": jurisdiction,
        "categories": sorted(category.value for category in request.categories or []),
        "language": request.language,
        "limit": request.limit,
    }
    encoded = json.dumps(canonical_filters, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _canonical_cursor_payload(payload: _CursorPayload) -> bytes:
    return json.dumps(payload.model_dump(mode="json"), sort_keys=True, separators=(",", ":")).encode("utf-8")


def _encode_cursor(
    *, after: str, filters: str, language: str, limit: int, secret: str
) -> str:
    payload = _CursorPayload(
        version=1,
        after=after,
        filters=filters,
        language=language,
        limit=limit,
    )
    signature = hmac.new(secret.encode("utf-8"), _canonical_cursor_payload(payload), hashlib.sha256).hexdigest()
    envelope = _SignedCursor(payload=payload, signature=signature)
    raw = json.dumps(envelope.model_dump(mode="json"), sort_keys=True, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _decode_cursor(
    cursor: str,
    *,
    filters: str,
    language: str,
    limit: int,
    secret: str,
) -> str:
    try:
        if not cursor or len(cursor) > 1024 or re.fullmatch(r"[A-Za-z0-9_-]+", cursor) is None:
            raise ValueError("invalid cursor encoding")
        if len(cursor) % 4 == 1:
            raise ValueError("invalid cursor encoding")
        padded = cursor + "=" * (-len(cursor) % 4)
        raw = base64.b64decode(padded, altchars=b"-_", validate=True)
        if base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii") != cursor:
            raise ValueError("non-canonical cursor encoding")
        envelope = _SignedCursor.model_validate_json(raw)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid pagination cursor.") from None
    expected_signature = hmac.new(
        secret.encode("utf-8"), _canonical_cursor_payload(envelope.payload), hashlib.sha256
    ).hexdigest()
    if (
        not hmac.compare_digest(envelope.signature, expected_signature)
        or envelope.payload.version != 1
        or _CURSOR_HASH.fullmatch(envelope.payload.filters) is None
        or not hmac.compare_digest(envelope.payload.filters, filters)
        or envelope.payload.language != language
        or envelope.payload.limit != limit
    ):
        raise HTTPException(status_code=400, detail="Invalid pagination cursor.") from None
    return envelope.payload.after


@contextmanager
def _read_snapshot(session: Session) -> Iterator[None]:
    """Keep all discovery reads within one SQLAlchemy and physical SQLite transaction."""
    with session.begin():
        connection = session.connection()
        if connection.dialect.name == "sqlite":
            dbapi_connection = connection.connection.driver_connection
            if not dbapi_connection.in_transaction:
                connection.exec_driver_sql("BEGIN")
        yield


def _jurisdiction_response(record: Any) -> JurisdictionResponse:
    return JurisdictionResponse(
        level=record.level,
        name=record.name,
        state_or_ut_code=record.state_or_ut_code,
    )


def _scheme_source_ids(scheme: SchemeRecord, rules: list[EligibilityRuleRecord] | None = None) -> set[str]:
    source_ids = set(scheme.source_ids)
    for benefit in scheme.benefits:
        source_ids.update(benefit.source_ids)
    for document in scheme.required_documents:
        source_ids.update(document.source_ids)
    for step in scheme.application_steps:
        source_ids.update(step.source_ids)
    for rule in rules or []:
        source_ids.update(rule.source_ids)
    return source_ids


def _search_item(
    scheme: SchemeRecord,
    language: str,
    sources_by_id: dict[str, SourceRecord],
) -> SchemeSearchItem:
    referenced_ids = set(scheme.source_ids)
    sources = tuple(
        SchemeSourceReference(
            source_id=source_id,
            title=sources_by_id[source_id].title,
            url=sources_by_id[source_id].url,
            verification_status=sources_by_id[source_id].verification_status,
        )
        for source_id in sorted(referenced_ids & sources_by_id.keys())
    )
    return SchemeSearchItem(
        scheme_id=scheme.scheme_id,
        name=scheme.translations.get(language, scheme.name),
        official_name=scheme.official_name,
        jurisdiction=_jurisdiction_response(scheme.jurisdiction),
        categories=tuple(scheme.categories),
        summary=scheme.summary,
        verification_status=scheme.verification_status,
        sources=sources,
        missing_source_ids=tuple(sorted(referenced_ids - sources_by_id.keys())),
    )


def _details_source(record: SourceRecord) -> SchemeSourceDetails:
    return SchemeSourceDetails(
        source_id=record.source_id,
        title=record.title,
        url=record.url,
        publisher=record.publisher,
        source_type=record.source_type,
        jurisdiction=_jurisdiction_response(record.jurisdiction),
        published_at=record.published_at,
        effective_from=record.effective_from,
        effective_until=record.effective_until,
        retrieved_at=record.retrieved_at,
        last_checked_at=record.last_checked_at,
        language=record.language,
        evidence_location=record.evidence_location,
        verification_status=record.verification_status,
    )


@router.post("/search", response_model=SchemeSearchResponse, summary="Search schemes")
def search_schemes(
    search_request: SchemeSearchRequest,
    request: Request,
    session: Session = Depends(get_db_session),
) -> SchemeSearchResponse:
    settings: Settings = request.app.state.settings
    if settings.scheme_search_cursor_secret is None:
        raise HTTPException(status_code=503, detail="Scheme search is unavailable.")
    secret = settings.scheme_search_cursor_secret.get_secret_value()
    filters = _filter_digest(search_request)
    after_scheme_id = (
        _decode_cursor(
            search_request.cursor,
            filters=filters,
            language=search_request.language,
            limit=search_request.limit,
            secret=secret,
        )
        if search_request.cursor
        else None
    )
    with _read_snapshot(session):
        jurisdiction = search_request.jurisdiction
        page = SchemeRepository(session).search(
            query=search_request.query,
            jurisdiction_level=(
                jurisdiction.level.value if jurisdiction and jurisdiction.level else None
            ),
            jurisdiction_name=jurisdiction.name if jurisdiction else None,
            state_or_ut_code=jurisdiction.state_or_ut_code if jurisdiction else None,
            categories=[category.value for category in search_request.categories or []],
            after_scheme_id=after_scheme_id,
            limit=search_request.limit + 1,
        )
        has_more = len(page) > search_request.limit
        schemes = page[: search_request.limit]
        source_ids = set().union(*(set(scheme.source_ids) for scheme in schemes)) if schemes else set()
        sources = SourceRepository(session).get_many(source_ids)
        sources_by_id = {source.source_id: source for source in sources}
        items = tuple(
            _search_item(scheme, search_request.language, sources_by_id) for scheme in schemes
        )
        next_cursor = (
            _encode_cursor(
                after=schemes[-1].scheme_id,
                filters=filters,
                language=search_request.language,
                limit=search_request.limit,
                secret=secret,
            )
            if has_more and schemes
            else None
        )
        return SchemeSearchResponse(items=items, next_cursor=next_cursor)


def _load_scheme_rules(
    repository: EligibilityRuleRepository, scheme: SchemeRecord
) -> tuple[list[EligibilityRuleRecord], tuple[str, ...]]:
    records: list[EligibilityRuleRecord] = []
    page = 1
    while True:
        batch = repository.list(scheme_id=scheme.scheme_id, page=page, page_size=MAX_PAGE_SIZE)
        records.extend(batch)
        if len(batch) < MAX_PAGE_SIZE:
            break
        page += 1

    records_by_id = {record.rule_id: record for record in records}
    referenced_ids = set(scheme.eligibility_rule_ids)
    rules = [
        records_by_id[rule_id]
        for rule_id in sorted(referenced_ids & records_by_id.keys())
    ]
    missing_ids = tuple(sorted(referenced_ids - records_by_id.keys()))
    return rules, missing_ids


@router.get("/{scheme_id}", response_model=SchemeDetailsResponse, summary="Get scheme details")
def get_scheme_details(
    scheme_id: str,
    session: Session = Depends(get_db_session),
) -> SchemeDetailsResponse:
    with _read_snapshot(session):
        scheme = SchemeRepository(session).get(scheme_id)
        if scheme is None:
            raise HTTPException(status_code=404, detail="Scheme not found.")

        rules, missing_rule_ids = _load_scheme_rules(EligibilityRuleRepository(session), scheme)
        required_source_ids = _scheme_source_ids(scheme, rules)
        sources = SourceRepository(session).get_many(required_source_ids)
        sources_by_id = {source.source_id: source for source in sources}
        return SchemeDetailsResponse(
            scheme_id=scheme.scheme_id,
            name=scheme.name,
            official_name=scheme.official_name,
            jurisdiction=_jurisdiction_response(scheme.jurisdiction),
            categories=tuple(scheme.categories),
            summary=scheme.summary,
            benefits=tuple(benefit_from_record(benefit) for benefit in scheme.benefits),
            eligibility_criteria=tuple(criterion_from_record(rule) for rule in rules),
            missing_rule_ids=missing_rule_ids,
            required_documents=tuple(
                {
                    "name": document.name,
                    "requirement_type": document.requirement_type,
                    "notes": document.notes,
                    "source_ids": tuple(document.source_ids),
                }
                for document in scheme.required_documents
            ),
            application_steps=tuple(
                application_step_from_record(step) for step in scheme.application_steps
            ),
            official_portal_url=scheme.official_portal_url,
            validity={
                "effective_from": scheme.validity.effective_from,
                "effective_until": scheme.validity.effective_until,
                "last_application_date": scheme.validity.last_application_date,
            },
            verification_status=scheme.verification_status,
            last_verified_at=scheme.last_verified_at,
            sources=tuple(
                _details_source(sources_by_id[source_id]) for source_id in sorted(sources_by_id)
            ),
            missing_source_ids=tuple(sorted(required_source_ids - sources_by_id.keys())),
        )
