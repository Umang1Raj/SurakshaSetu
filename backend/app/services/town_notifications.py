"""Reusable State/UT subsequent town notification ingestion framework."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
from typing import Annotated, Sequence

from pydantic import Field, StrictBool, StrictInt, StrictStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.geography_models import TownNotificationORM
from app.db.policy_review_models import PolicyAuditEventORM
from app.db.policy_review_repository import PolicyReviewRepository
from app.schemas.geography import GeographicClassification, GeographicVerificationStatus
from app.schemas.knowledge_base.common import IsoDate, NonEmptyString, StrictModel, UriString


class TownNotificationRecord(StrictModel):
    notification_number: NonEmptyString
    issuing_authority: NonEmptyString
    state_or_ut: NonEmptyString
    publication_date: IsoDate
    effective_date: IsoDate
    town_name: NonEmptyString
    census_code: StrictStr | None = None
    ulb_code: StrictStr | None = None
    geographic_classification: GeographicClassification = GeographicClassification.SUBSEQUENTLY_NOTIFIED_TOWN
    source_url: UriString
    document_digest: Annotated[StrictStr, Field(pattern=r"^[0-9a-f]{64}$")] | None = None
    review_status: StrictStr = "unreviewed"
    verification_status: GeographicVerificationStatus = GeographicVerificationStatus.UNVERIFIED


class TownNotificationResponse(StrictModel):
    notification_id: NonEmptyString
    notification_number: NonEmptyString
    issuing_authority: NonEmptyString
    state_or_ut: NonEmptyString
    publication_date: IsoDate
    effective_date: IsoDate
    town_name: NonEmptyString
    census_code: StrictStr | None = None
    ulb_code: StrictStr | None = None
    geographic_classification: GeographicClassification
    source_url: UriString
    document_digest: StrictStr | None = None
    review_status: StrictStr
    verification_status: GeographicVerificationStatus
    submitted_by: NonEmptyString
    created_at: NonEmptyString
    duplicate: StrictBool = False


class NotificationIngestionSummary(StrictModel):
    total_received: StrictInt = Field(ge=0)
    accepted_count: StrictInt = Field(ge=0)
    duplicate_count: StrictInt = Field(ge=0)


def ingest_town_notifications(
    notifications: Sequence[TownNotificationRecord],
) -> tuple[list[TownNotificationRecord], NotificationIngestionSummary]:
    """Validate and deduplicate State/UT town notifications without auto-verifying."""
    accepted: list[TownNotificationRecord] = []
    seen_keys: set[tuple[str, str, str]] = set()
    dupes = 0

    for item in notifications:
        key = (
            item.notification_number.strip().lower(),
            item.state_or_ut.strip().lower(),
            (item.census_code or item.town_name).strip().lower(),
        )
        if key in seen_keys:
            dupes += 1
            continue
        seen_keys.add(key)
        accepted.append(
            item.model_copy(
                update={
                    "review_status": "unreviewed",
                    "verification_status": GeographicVerificationStatus.UNVERIFIED,
                }
            )
        )

    return accepted, NotificationIngestionSummary(
        total_received=len(notifications),
        accepted_count=len(accepted),
        duplicate_count=dupes,
    )


def _build_dedupe_key(item: TownNotificationRecord) -> str:
    return "|".join(
        [
            item.notification_number.strip().lower(),
            item.state_or_ut.strip().lower(),
            (item.census_code or item.town_name).strip().lower(),
        ]
    )


def _orm_to_response(row: TownNotificationORM, *, duplicate: bool = False) -> TownNotificationResponse:
    return TownNotificationResponse(
        notification_id=row.notification_id,
        notification_number=row.notification_number,
        issuing_authority=row.issuing_authority,
        state_or_ut=row.state_or_ut,
        publication_date=row.publication_date,
        effective_date=row.effective_date,
        town_name=row.town_name,
        census_code=row.census_code,
        ulb_code=row.ulb_code,
        geographic_classification=GeographicClassification(row.geographic_classification),
        source_url=row.source_url,
        document_digest=row.document_digest,
        review_status=row.review_status,
        verification_status=GeographicVerificationStatus(row.verification_status),
        submitted_by=row.submitted_by,
        created_at=row.created_at,
        duplicate=duplicate,
    )


def submit_town_notification(
    session: Session,
    payload: TownNotificationRecord,
    *,
    submitted_by: str,
) -> TownNotificationResponse:
    """Persist a town notification idempotently, always starting unverified."""
    dedupe_key = _build_dedupe_key(payload)
    existing = session.scalar(select(TownNotificationORM).where(TownNotificationORM.dedupe_key == dedupe_key))
    if existing is not None:
        return _orm_to_response(existing, duplicate=True)

    now_iso = datetime.now(timezone.utc).isoformat()
    notification_id = f"TN-{hashlib.sha256(dedupe_key.encode('utf-8')).hexdigest()[:16]}"
    row = TownNotificationORM(
        notification_id=notification_id,
        dedupe_key=dedupe_key,
        notification_number=payload.notification_number,
        issuing_authority=payload.issuing_authority,
        state_or_ut=payload.state_or_ut,
        publication_date=payload.publication_date,
        effective_date=payload.effective_date,
        town_name=payload.town_name,
        census_code=payload.census_code,
        ulb_code=payload.ulb_code,
        geographic_classification=payload.geographic_classification.value,
        source_url=str(payload.source_url),
        document_digest=payload.document_digest,
        review_status="unreviewed",
        verification_status=GeographicVerificationStatus.UNVERIFIED.value,
        submitted_by=submitted_by,
        created_at=now_iso,
    )
    session.add(row)
    PolicyReviewRepository(session).append_audit_event(
        PolicyAuditEventORM(
            actor_subject_id=submitted_by,
            actor_issuer="local-oidc",
            action="submit_town_notification",
            entity_type="town_notification",
            entity_id=notification_id,
            previous_state=None,
            new_state=GeographicVerificationStatus.UNVERIFIED.value,
            reason="Town notification intake (unverified)",
            digest=payload.document_digest,
            outcome="success",
            occurred_at=datetime.now(timezone.utc),
        )
    )
    session.commit()
    session.refresh(row)
    return _orm_to_response(row, duplicate=False)


def list_town_notifications(session: Session) -> list[TownNotificationResponse]:
    rows = session.scalars(select(TownNotificationORM).order_by(TownNotificationORM.created_at.desc())).all()
    return [_orm_to_response(row) for row in rows]


def get_town_notification(session: Session, notification_id: str) -> TownNotificationResponse | None:
    row = session.get(TownNotificationORM, notification_id)
    if row is None:
        return None
    return _orm_to_response(row)
