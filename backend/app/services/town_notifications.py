"""Reusable State/UT subsequent town notification ingestion framework."""

from __future__ import annotations

from typing import Annotated, Sequence

from pydantic import Field, StrictInt, StrictStr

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
    document_digest: Annotated[StrictStr, Field(pattern=r"^[0-9a-f]{64}$")]
    review_status: StrictStr = "unreviewed"
    verification_status: GeographicVerificationStatus = GeographicVerificationStatus.UNVERIFIED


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
