"""Strict operational contracts for the nationwide research registry.

These contracts describe research coordination. They do not duplicate scheme,
source, or eligibility facts and are not public API response models.
"""

from __future__ import annotations

import ipaddress
import re
import unicodedata
from datetime import datetime, timezone
from enum import StrEnum
from typing import Annotated, Any
from urllib.parse import urlsplit, urlunsplit

from pydantic import AfterValidator, Field, StrictBool, StrictInt, StrictStr, field_validator, model_validator

from app.schemas.knowledge_base import Category, JurisdictionLevel
from app.schemas.knowledge_base.common import AwareDateTime, IsoDate, RecordId, StrictModel, UriString


BoundedName = Annotated[StrictStr, Field(min_length=1, max_length=200)]
BoundedText = Annotated[StrictStr, Field(max_length=4000)]
RegistryId = Annotated[StrictStr, Field(min_length=3, max_length=80, pattern=r"^[a-z0-9][a-z0-9._-]*$")]
EvidenceReference = Annotated[StrictStr, Field(min_length=1, max_length=1000)]
ActorId = Annotated[StrictStr, Field(min_length=1, max_length=200)]


def normalize_jurisdiction_name(value: str) -> str:
    """Normalize names for matching without changing their displayed form."""
    compatibility_normalized = unicodedata.normalize("NFKC", value)
    return " ".join(compatibility_normalized.split()).casefold()


class AuthorityType(StrEnum):
    UNION_MINISTRY = "union_ministry"
    UNION_DEPARTMENT = "union_department"
    STATE_DEPARTMENT = "state_department"
    UT_DEPARTMENT = "ut_department"
    GOVERNMENT_AGENCY = "government_agency"
    STATUTORY_AUTHORITY = "statutory_authority"
    OTHER_GOVERNMENT_BODY = "other_government_body"


class PortalType(StrEnum):
    NATIONAL_SCHEME_DIRECTORY = "national_scheme_directory"
    MINISTRY_OR_DEPARTMENT = "ministry_or_department"
    STATE_OR_UT_DEPARTMENT = "state_or_ut_department"
    GOVERNMENT_SERVICE = "government_service"
    APPLICATION = "application"
    NOTIFICATION_REPOSITORY = "notification_repository"
    DOCUMENT_REPOSITORY = "document_repository"
    OTHER = "other"


class OfficialDomainStatus(StrEnum):
    UNVERIFIED = "unverified"
    VERIFIED = "verified"
    REJECTED = "rejected"


class AvailabilityStatus(StrEnum):
    UNKNOWN = "unknown"
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"


class ResearchTaskType(StrEnum):
    PORTAL_REVIEW = "portal_review"
    JURISDICTION_CATEGORY_RESEARCH = "jurisdiction_category_research"
    AUTHORITY_RESEARCH = "authority_research"
    SOURCE_REVIEW = "source_review"
    FOLLOW_UP = "follow_up"


class ResearchTaskStatus(StrEnum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    BLOCKED = "blocked"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class ResearchPriority(StrEnum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    URGENT = "urgent"


class ResearchOutcome(StrEnum):
    CANDIDATES_IDENTIFIED = "candidates_identified"
    NO_CANDIDATES_FOUND = "no_candidates_found"
    FOLLOW_UP_REQUIRED = "follow_up_required"
    SOURCE_INACCESSIBLE = "source_inaccessible"
    EVIDENCE_INSUFFICIENT = "evidence_insufficient"


class CoverageStatus(StrEnum):
    IN_PROGRESS = "in_progress"
    COMPLETED_WITH_CANDIDATES = "completed_with_candidates"
    COMPLETED_NO_CANDIDATES = "completed_no_candidates"
    BLOCKED = "blocked"
    RECHECK_DUE = "recheck_due"


class AssessmentMethod(StrEnum):
    PORTAL_REVIEW = "portal_review"
    DOCUMENT_REVIEW = "document_review"
    MANUAL_RESEARCH = "manual_research"
    OTHER = "other"


class AuditAction(StrEnum):
    CREATED = "created"
    UPDATED = "updated"
    STATUS_CHANGED = "status_changed"
    SCOPE_CHANGED = "scope_changed"
    SEEDED = "seeded"


class JurisdictionAlias(StrictModel):
    name: BoundedName
    source_url: Annotated[UriString, Field(max_length=2000)]
    reviewed_at: AwareDateTime

    @field_validator("name")
    @classmethod
    def validate_name_not_blank(cls, value: str) -> str:
        if not normalize_jurisdiction_name(value):
            raise ValueError("alias name must contain non-whitespace characters")
        return value


class ExternalJurisdictionIdentifier(StrictModel):
    code_system: Annotated[StrictStr, Field(min_length=1, max_length=80)]
    code: Annotated[StrictStr, Field(min_length=1, max_length=80)]

    @model_validator(mode="after")
    def validate_lgd_code(self) -> "ExternalJurisdictionIdentifier":
        if self.code_system == "LGD" and not self.code.isdigit():
            raise ValueError("LGD identifier must contain the numeric code from the directory")
        return self


class JurisdictionRosterCounts(StrictModel):
    central: StrictInt = Field(ge=0)
    state: StrictInt = Field(ge=0)
    union_territory: StrictInt = Field(ge=0)


class JurisdictionReferenceMetadata(StrictModel):
    dataset: BoundedName
    code_system: StrictStr
    lgd_updated_at: AwareDateTime
    data_gov_dataset_updated_at: IsoDate
    retrieved_at: AwareDateTime
    retrieval_date: IsoDate
    sources: list[UriString] = Field(min_length=1)
    field_names: list[BoundedName] = Field(min_length=1)
    roster_counts: JurisdictionRosterCounts


def _http_base_url(value: str) -> str:
    parsed = urlsplit(value)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
        raise ValueError("portal URL must be an absolute HTTP or HTTPS URL")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("portal URL must not contain credentials")
    if parsed.query or parsed.fragment:
        raise ValueError("portal base URL must not contain a query or fragment")
    try:
        port = parsed.port
        try:
            address = ipaddress.ip_address(parsed.hostname)
            hostname = address.compressed.lower()
            if address.version == 6:
                hostname = f"[{hostname}]"
        except ValueError:
            hostname = parsed.hostname.encode("idna").decode("ascii").lower().rstrip(".")
            if len(hostname) > 253 or any(
                not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", label)
                for label in hostname.split(".")
            ):
                raise ValueError("portal URL must contain a valid hostname")
        if port == (443 if parsed.scheme.lower() == "https" else 80):
            port = None
        authority = hostname if port is None else f"{hostname}:{port}"
    except (UnicodeError, ValueError) as exc:
        raise ValueError("portal URL must contain a valid hostname and port") from exc
    path = parsed.path.rstrip("/")
    return urlunsplit((parsed.scheme.lower(), authority, path, "", ""))


CanonicalBaseUrl = Annotated[StrictStr, AfterValidator(_http_base_url)]


class JurisdictionCreate(StrictModel):
    jurisdiction_id: RegistryId
    level: JurisdictionLevel
    canonical_name: BoundedName
    external_code_system: StrictStr | None = Field(default=None, max_length=80)
    external_code: StrictStr | None = Field(default=None, max_length=80)
    is_active: StrictBool = True
    aliases: list[JurisdictionAlias] = Field(default_factory=list)
    reference_source_url: Annotated[UriString, Field(max_length=2000)]
    reference_retrieved_at: AwareDateTime

    @model_validator(mode="after")
    def validate_external_identifier(self) -> "JurisdictionCreate":
        if (self.external_code_system is None) != (self.external_code is None):
            raise ValueError("external_code_system and external_code must be set together")
        if self.level is JurisdictionLevel.CENTRAL and self.external_code is not None:
            raise ValueError("Central Government uses an application-owned identity, not an LGD code")
        if self.external_code_system == "LGD" and (self.external_code is None or not self.external_code.isdigit()):
            raise ValueError("LGD identifier must contain the numeric code from the directory")
        names = [self.canonical_name, *(alias.name for alias in self.aliases)]
        normalized_names = [normalize_jurisdiction_name(name) for name in names]
        if len(normalized_names) != len(set(normalized_names)):
            raise ValueError("canonical jurisdiction name and aliases must be unique")
        return self


class JurisdictionUpdate(StrictModel):
    canonical_name: BoundedName | None = None
    external_code_system: StrictStr | None = Field(default=None, max_length=80)
    external_code: StrictStr | None = Field(default=None, max_length=80)
    is_active: StrictBool | None = None
    aliases: list[JurisdictionAlias] | None = None

    @model_validator(mode="after")
    def validate_external_identifier_patch(self) -> "JurisdictionUpdate":
        fields = self.model_fields_set
        if ("external_code_system" in fields) != ("external_code" in fields):
            raise ValueError("external_code_system and external_code must be updated together")
        if self.aliases is not None:
            normalized_aliases = [normalize_jurisdiction_name(alias.name) for alias in self.aliases]
            if len(normalized_aliases) != len(set(normalized_aliases)):
                raise ValueError("jurisdiction aliases must be unique")
        return self


class JurisdictionReference(StrictModel):
    jurisdiction_id: RegistryId
    level: JurisdictionLevel
    canonical_name: BoundedName
    external_identifier: ExternalJurisdictionIdentifier | None = None
    is_active: StrictBool


class AuthorityCreate(StrictModel):
    authority_id: RegistryId
    official_name: BoundedName
    authority_type: AuthorityType
    jurisdiction_id: RegistryId
    parent_authority_id: RegistryId | None = None
    official_website_url: CanonicalBaseUrl | None = None
    is_active: StrictBool = True
    reviewed_at: AwareDateTime | None = None
    administrative_notes: BoundedText | None = None

    @model_validator(mode="after")
    def prohibit_self_parent(self) -> "AuthorityCreate":
        if self.parent_authority_id == self.authority_id:
            raise ValueError("authority cannot be its own parent")
        return self


class AuthorityUpdate(StrictModel):
    official_name: BoundedName | None = None
    authority_type: AuthorityType | None = None
    jurisdiction_id: RegistryId | None = None
    parent_authority_id: RegistryId | None = None
    official_website_url: CanonicalBaseUrl | None = None
    is_active: StrictBool | None = None
    reviewed_at: AwareDateTime | None = None
    administrative_notes: BoundedText | None = None


class PortalCreate(StrictModel):
    portal_id: RegistryId
    portal_name: BoundedName
    canonical_base_url: CanonicalBaseUrl
    official_domain: StrictStr | None = Field(default=None, max_length=253)
    portal_type: PortalType
    responsible_authority_id: RegistryId | None = None
    official_domain_status: OfficialDomainStatus = OfficialDomainStatus.UNVERIFIED
    availability_status: AvailabilityStatus = AvailabilityStatus.UNKNOWN
    last_checked_at: AwareDateTime | None = None
    next_review_at: AwareDateTime | None = None
    verification_evidence: list[EvidenceReference] = Field(default_factory=list)
    reviewed_at: AwareDateTime | None = None
    reviewed_by: StrictStr | None = Field(default=None, max_length=200)
    administrative_notes: BoundedText | None = None

    @field_validator("official_domain")
    @classmethod
    def validate_official_domain(cls, value: str | None) -> str | None:
        if value is not None:
            value = value.strip().lower().rstrip(".")
            if not value or "/" in value or ":" in value or "@" in value:
                raise ValueError("official_domain must be a hostname")
            _http_base_url(f"https://{value}")
        return value

    @model_validator(mode="after")
    def validate_review_status(self) -> "PortalCreate":
        if self.official_domain_status is not OfficialDomainStatus.UNVERIFIED:
            if not self.verification_evidence or not self.reviewed_at or not self.reviewed_by:
                raise ValueError("reviewed domain decision requires evidence and human review metadata")
        if self.availability_status is not AvailabilityStatus.UNKNOWN and self.last_checked_at is None:
            raise ValueError("known availability requires last_checked_at")
        return self


class PortalUpdate(StrictModel):
    portal_name: BoundedName | None = None
    canonical_base_url: CanonicalBaseUrl | None = None
    official_domain: StrictStr | None = Field(default=None, max_length=253)
    portal_type: PortalType | None = None
    responsible_authority_id: RegistryId | None = None
    official_domain_status: OfficialDomainStatus | None = None
    availability_status: AvailabilityStatus | None = None
    last_checked_at: AwareDateTime | None = None
    next_review_at: AwareDateTime | None = None
    verification_evidence: list[EvidenceReference] | None = None
    reviewed_at: AwareDateTime | None = None
    reviewed_by: StrictStr | None = Field(default=None, max_length=200)
    administrative_notes: BoundedText | None = None

    @model_validator(mode="after")
    def validate_status_update(self) -> "PortalUpdate":
        if self.official_domain_status is not None and self.official_domain_status is not OfficialDomainStatus.UNVERIFIED:
            if not self.verification_evidence or not self.reviewed_at or not self.reviewed_by:
                raise ValueError("reviewed domain decision requires evidence and human review metadata")
        if self.availability_status is not None and self.availability_status is not AvailabilityStatus.UNKNOWN:
            if self.last_checked_at is None:
                raise ValueError("known availability update requires last_checked_at")
        return self


class PortalJurisdictionCreate(StrictModel):
    portal_id: RegistryId
    jurisdiction_id: RegistryId
    scope_notes: BoundedText | None = None
    evidence_reference: EvidenceReference | None = None


class PortalCategoryCreate(StrictModel):
    portal_id: RegistryId
    category: Category


class ResearchTaskCreate(StrictModel):
    task_id: RegistryId
    jurisdiction_id: RegistryId | None = None
    category: Category | None = None
    portal_id: RegistryId | None = None
    authority_id: RegistryId | None = None
    source_id: RecordId | None = None
    task_type: ResearchTaskType
    status: ResearchTaskStatus = ResearchTaskStatus.OPEN
    priority: ResearchPriority = ResearchPriority.NORMAL
    assigned_to: StrictStr | None = Field(default=None, max_length=200)
    created_by: ActorId
    due_at: AwareDateTime | None = None
    completed_at: AwareDateTime | None = None
    completion_outcome: ResearchOutcome | None = None
    completion_notes: BoundedText | None = None
    completion_method: BoundedName | None = None
    evidence_references: list[EvidenceReference] = Field(default_factory=list)
    blocked_reason: BoundedText | None = None
    cancelled_reason: BoundedText | None = None

    @model_validator(mode="after")
    def validate_status_metadata(self) -> "ResearchTaskCreate":
        if self.task_type is ResearchTaskType.PORTAL_REVIEW and self.portal_id is None:
            raise ValueError("portal review task requires portal_id")
        if self.task_type is ResearchTaskType.JURISDICTION_CATEGORY_RESEARCH and (
            self.jurisdiction_id is None or self.category is None
        ):
            raise ValueError("jurisdiction/category research task requires both scope fields")
        if self.task_type is ResearchTaskType.AUTHORITY_RESEARCH and self.authority_id is None:
            raise ValueError("authority research task requires authority_id")
        if self.task_type is ResearchTaskType.SOURCE_REVIEW and self.source_id is None:
            raise ValueError("source review task requires source_id")
        if not any((self.jurisdiction_id, self.portal_id, self.authority_id, self.source_id)):
            raise ValueError("research task requires a jurisdiction, portal, authority, or source scope")
        if self.status is ResearchTaskStatus.BLOCKED and not self.blocked_reason:
            raise ValueError("blocked task requires a reason")
        if self.status is ResearchTaskStatus.CANCELLED and not self.cancelled_reason:
            raise ValueError("cancelled task requires a reason")
        if self.status is ResearchTaskStatus.COMPLETED and not self.is_complete():
            raise ValueError("completed task requires completion date, outcome, method, notes, and evidence")
        if self.status is not ResearchTaskStatus.COMPLETED and any((
            self.completed_at, self.completion_outcome, self.completion_notes,
            self.completion_method, self.evidence_references,
        )):
            raise ValueError("completion metadata is allowed only for a completed task")
        if self.status is not ResearchTaskStatus.BLOCKED and self.blocked_reason is not None:
            raise ValueError("blocked_reason is allowed only for a blocked task")
        if self.status is not ResearchTaskStatus.CANCELLED and self.cancelled_reason is not None:
            raise ValueError("cancelled_reason is allowed only for a cancelled task")
        return self

    def is_complete(self) -> bool:
        return bool(
            self.completed_at
            and self.completion_outcome
            and self.completion_method
            and self.completion_notes
            and self.evidence_references
        )


class ResearchTaskTransition(StrictModel):
    status: ResearchTaskStatus
    actor_id: ActorId
    reason: BoundedText | None = None
    completed_at: AwareDateTime | None = None
    completion_outcome: ResearchOutcome | None = None
    completion_notes: BoundedText | None = None
    completion_method: BoundedName | None = None
    evidence_references: list[EvidenceReference] = Field(default_factory=list)


class CoverageAssessmentCreate(StrictModel):
    assessment_id: RegistryId
    jurisdiction_id: RegistryId
    category: Category
    status: CoverageStatus
    assessment_method: AssessmentMethod | None = None
    assessed_at: AwareDateTime | None = None
    reviewed_at: AwareDateTime | None = None
    reviewed_by: StrictStr | None = Field(default=None, max_length=200)
    next_review_at: AwareDateTime | None = None
    evidence_references: list[EvidenceReference] = Field(default_factory=list)
    assessment_notes: BoundedText | None = None
    status_reason: BoundedText | None = None

    @model_validator(mode="after")
    def validate_completed_assessment(self) -> "CoverageAssessmentCreate":
        if self.status in {CoverageStatus.COMPLETED_WITH_CANDIDATES, CoverageStatus.COMPLETED_NO_CANDIDATES}:
            if not self.assessment_method or not self.assessed_at or not self.evidence_references:
                raise ValueError("completed assessment requires method, assessed_at, and evidence")
        if self.status is CoverageStatus.BLOCKED and not self.status_reason:
            raise ValueError("blocked assessment requires a reason")
        if self.status is not CoverageStatus.BLOCKED and self.status_reason is not None:
            raise ValueError("status_reason is only valid for a blocked assessment")
        return self


class RegistryChangeEvent(StrictModel):
    event_id: RegistryId
    actor_id: ActorId
    action: AuditAction
    entity_type: Annotated[StrictStr, Field(pattern=r"^(jurisdiction|authority|portal|research_task|coverage_assessment)$")]
    jurisdiction_id: RegistryId | None = None
    authority_id: RegistryId | None = None
    portal_id: RegistryId | None = None
    research_task_id: RegistryId | None = None
    coverage_assessment_id: RegistryId | None = None
    context: BoundedText | None = None
    changed_fields: list[Annotated[StrictStr, Field(min_length=1, max_length=100)]] = Field(default_factory=list)
    before_after: dict[str, Any] = Field(default_factory=dict)
    evidence_references: list[EvidenceReference] = Field(default_factory=list)
    created_at: AwareDateTime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @model_validator(mode="after")
    def validate_typed_target(self) -> "RegistryChangeEvent":
        targets = {
            "jurisdiction": self.jurisdiction_id,
            "authority": self.authority_id,
            "portal": self.portal_id,
            "research_task": self.research_task_id,
            "coverage_assessment": self.coverage_assessment_id,
        }
        if sum(value is not None for value in targets.values()) != 1:
            raise ValueError("audit event must identify exactly one typed target")
        if targets[self.entity_type] is None:
            raise ValueError("audit entity_type must match its typed target")
        return self
