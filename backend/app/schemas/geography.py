"""Normalized schemas for PMAY-U 2.0 geographic eligibility data and lookup."""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Any

from pydantic import Field, StrictBool, StrictInt, StrictStr

from .knowledge_base.common import AwareDateTime, IsoDate, NonEmptyString, StrictModel, UriString


class GeographicClassification(StrEnum):
    CENSUS_2011_STATUTORY_TOWN = "census_2011_statutory_town"
    SUBSEQUENTLY_NOTIFIED_TOWN = "subsequently_notified_town"
    NOTIFIED_PLANNING_AREA = "notified_planning_area"
    NOTIFIED_DEVELOPMENT_AREA = "notified_development_area"
    INDUSTRIAL_DEVELOPMENT_AUTHORITY = "industrial_development_authority"
    SPECIAL_AREA_DEVELOPMENT_AUTHORITY = "special_area_development_authority"
    URBAN_DEVELOPMENT_AUTHORITY = "urban_development_authority"
    LGD_ULB_IDENTITY = "lgd_ulb_identity"
    UNRESOLVED_LOCATION = "unresolved_location"


class GeographicVerificationStatus(StrEnum):
    UNVERIFIED = "unverified"
    VERIFIED = "verified"
    CONFLICTING = "conflicting"
    UNRESOLVED = "unresolved"
    STALE = "stale"


class AddressProvenance(StrEnum):
    APPLICANT_SELF_DECLARED = "applicant_self_declared"
    APPLICANT_PIN_CODE = "applicant_pin_code"
    DOCUMENTARY_EVIDENCE = "documentary_evidence"
    OFFICIAL_DATASET_MATCH = "official_dataset_match"
    OFFICIALLY_VERIFIED_NOTIFICATION = "officially_verified_notification"


class LookupOutcome(StrEnum):
    MATCHED = "matched"
    NOT_MATCHED = "not_matched"
    UNKNOWN = "unknown"


class GeographicSourceMetadata(StrictModel):
    source_id: NonEmptyString
    source_title: NonEmptyString = "PMAY Geographic Dataset"
    source_url: UriString
    retrieved_at: AwareDateTime
    published_at: IsoDate | None = None
    effective_from: IsoDate | None = None
    effective_until: IsoDate | None = None
    data_version: StrictInt = Field(ge=1)
    source_digest: Annotated[StrictStr, Field(pattern=r"^[0-9a-f]{64}$")]
    verification_status: GeographicVerificationStatus = GeographicVerificationStatus.UNVERIFIED
    last_checked_at: AwareDateTime | None = None
    coverage_complete: StrictBool = False
    includes_subsequent_notifications: StrictBool = False


class NormalizedGeographicRecord(StrictModel):
    record_key: NonEmptyString
    state_name: NonEmptyString
    state_code: StrictStr | None = None
    district_name: StrictStr | None = None
    district_code: StrictStr | None = None
    sub_district_name: StrictStr | None = None
    sub_district_code: StrictStr | None = None
    locality_name: NonEmptyString
    census_code: StrictStr | None = None
    ulb_code: StrictStr | None = None
    development_authority_name: StrictStr | None = None
    classification: GeographicClassification
    pmay_coverage_category: StrictStr | None = None
    source_metadata: GeographicSourceMetadata
    verification_status: GeographicVerificationStatus = GeographicVerificationStatus.UNVERIFIED
    raw_source_values: dict[str, Any] = Field(default_factory=dict)
    unresolved_reason: StrictStr | None = None


class IngestionValidationError(StrictModel):
    row_number: StrictInt = Field(ge=1)
    error_code: NonEmptyString
    message: NonEmptyString
    raw_row: dict[str, Any] = Field(default_factory=dict)


class IngestionSummary(StrictModel):
    source_id: NonEmptyString
    data_version: StrictInt = Field(ge=1)
    source_digest: Annotated[StrictStr, Field(pattern=r"^[0-9a-f]{64}$")]
    total_rows_read: StrictInt = Field(ge=0)
    normalized_records: StrictInt = Field(ge=0)
    unresolved_records: StrictInt = Field(ge=0)
    duplicate_records: StrictInt = Field(ge=0)
    conflicting_records: StrictInt = Field(ge=0)
    skipped_as_idempotent: StrictBool = False
    validation_errors: list[IngestionValidationError] = Field(default_factory=list)


class GeographicLookupRequest(StrictModel):
    state_code: StrictStr | None = None
    state_name: StrictStr | None = None
    district_code: StrictStr | None = None
    district_name: StrictStr | None = None
    sub_district_code: StrictStr | None = None
    census_code: StrictStr | None = None
    ulb_code: StrictStr | None = None
    locality_name: StrictStr | None = None
    pin_code: StrictStr | None = None
    provenance: AddressProvenance = AddressProvenance.APPLICANT_SELF_DECLARED


class GeographicLookupResult(StrictModel):
    outcome: LookupOutcome
    matched_records: list[NormalizedGeographicRecord] = Field(default_factory=list)
    lgd_cross_references: list[NormalizedGeographicRecord] = Field(default_factory=list)
    administrative_hierarchy: dict[str, str | None] = Field(default_factory=dict)
    coverage_classifications: list[GeographicClassification] = Field(default_factory=list)
    source_versions: dict[str, int] = Field(default_factory=dict)
    source_digests: dict[str, str] = Field(default_factory=dict)
    source_verification_statuses: dict[str, GeographicVerificationStatus] = Field(default_factory=dict)
    source_last_checked: dict[str, str | None] = Field(default_factory=dict)
    provenance_used: AddressProvenance
    unresolved_reasons: list[str] = Field(default_factory=list)
    authoritative_eligibility_decision: StrictBool = False
