from enum import StrEnum
from typing import Annotated

from pydantic import Field, StrictStr, model_validator

from .common import (
    AwareDateTime,
    IsoDate,
    Jurisdiction,
    NonEmptyString,
    RecordId,
    StrictModel,
    UniqueRecordIds,
    UriString,
)


class SourceType(StrEnum):
    SCHEME_GUIDELINE = "scheme_guideline"
    GOVERNMENT_ORDER = "government_order"
    OFFICIAL_NOTIFICATION = "official_notification"
    OFFICIAL_SCHEME_PORTAL = "official_scheme_portal"
    DEPARTMENT_PAGE = "department_page"
    APPLICATION_PORTAL = "application_portal"
    OFFICIAL_FAQ = "official_faq"
    OTHER_OFFICIAL = "other_official"


class VerificationStatus(StrEnum):
    UNVERIFIED = "unverified"
    IN_REVIEW = "in_review"
    VERIFIED = "verified"
    UNAVAILABLE = "unavailable"
    SUPERSEDED = "superseded"
    CONFLICTING = "conflicting"


class SourceRecord(StrictModel):
    source_id: RecordId
    title: NonEmptyString
    url: UriString
    publisher: NonEmptyString
    source_type: SourceType
    jurisdiction: Jurisdiction
    published_at: IsoDate | None = None
    effective_from: IsoDate | None = None
    effective_until: IsoDate | None = None
    retrieved_at: AwareDateTime
    last_checked_at: AwareDateTime | None = None
    language: StrictStr | None = None
    evidence_location: StrictStr | None = None
    verification_status: VerificationStatus
    reviewed_at: AwareDateTime | None
    reviewed_by: StrictStr | None
    review_notes: StrictStr | None = None
    supersedes_source_ids: UniqueRecordIds = Field(default_factory=list)

    @model_validator(mode="after")
    def require_source_review_metadata(self) -> "SourceRecord":
        if self.verification_status is VerificationStatus.VERIFIED:
            if self.reviewed_at is None:
                raise ValueError("verified sources require reviewed_at")
            if self.reviewed_by is None or len(self.reviewed_by) == 0:
                raise ValueError("verified sources require a non-empty reviewed_by")
        return self
