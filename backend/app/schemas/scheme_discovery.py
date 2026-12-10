"""Strict request and response contracts for scheme discovery."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr, field_validator, model_validator

from app.schemas.knowledge_base import (
    ApplicationStep,
    Benefit,
    Category,
    DocumentRequirement,
    EligibilityRuleRecord,
    EvaluationSupport,
    FieldType,
    JurisdictionLevel,
    RuleOperator,
    RuleVerificationStatus,
    SchemeVerificationStatus,
    SourceType,
    SourceVerificationStatus,
)
from app.schemas.knowledge_base.common import LanguageTag


class DiscoveryModel(BaseModel):
    # Primitive input fields below use StrictStr/StrictInt explicitly. Enum
    # values still need to accept their JSON string representation.
    model_config = ConfigDict(extra="forbid", frozen=True, from_attributes=True)


class DiscoveryResponseModel(DiscoveryModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, from_attributes=True)


class JurisdictionFilter(DiscoveryModel):
    level: JurisdictionLevel | None = None
    name: StrictStr | None = Field(default=None, min_length=1, max_length=200)
    state_or_ut_code: StrictStr | None = Field(default=None, min_length=1, max_length=16)

    @field_validator("name", "state_or_ut_code")
    @classmethod
    def trim_filter_values(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("must not be blank")
        return value

    @model_validator(mode="after")
    def require_filter(self) -> "JurisdictionFilter":
        if self.level is None and self.name is None and self.state_or_ut_code is None:
            raise ValueError("at least one jurisdiction filter must be provided")
        return self


class SchemeSearchRequest(DiscoveryModel):
    query: StrictStr | None = Field(default=None, max_length=200)
    jurisdiction: JurisdictionFilter | None = None
    categories: list[Category] | None = Field(default=None, max_length=13)
    language: LanguageTag = "en"
    limit: StrictInt = Field(default=10, ge=1, le=50)
    cursor: StrictStr | None = Field(default=None, min_length=1, max_length=1024)

    @field_validator("query")
    @classmethod
    def normalize_query(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @field_validator("categories")
    @classmethod
    def require_unique_categories(cls, value: list[Category] | None) -> list[Category] | None:
        if value is not None and len(value) != len(set(value)):
            raise ValueError("categories must be unique")
        return value


class JurisdictionResponse(DiscoveryResponseModel):
    level: JurisdictionLevel
    name: StrictStr
    state_or_ut_code: StrictStr | None


class SchemeSourceReference(DiscoveryResponseModel):
    source_id: StrictStr
    title: StrictStr
    url: StrictStr
    verification_status: SourceVerificationStatus


class SchemeSearchItem(DiscoveryResponseModel):
    scheme_id: StrictStr
    name: StrictStr
    official_name: StrictStr | None
    jurisdiction: JurisdictionResponse
    categories: tuple[Category, ...]
    summary: StrictStr
    verification_status: SchemeVerificationStatus
    sources: tuple[SchemeSourceReference, ...]
    missing_source_ids: tuple[StrictStr, ...]


class SchemeSearchResponse(DiscoveryResponseModel):
    items: tuple[SchemeSearchItem, ...]
    next_cursor: StrictStr | None


class BenefitResponse(DiscoveryResponseModel):
    description: StrictStr
    amount: Any | None
    currency: StrictStr | None
    frequency: StrictStr | None
    source_ids: tuple[StrictStr, ...]


class DocumentRequirementResponse(DiscoveryResponseModel):
    name: StrictStr
    requirement_type: DocumentRequirement.RequirementType
    notes: StrictStr | None
    source_ids: tuple[StrictStr, ...]


class ApplicationStepResponse(DiscoveryResponseModel):
    step_number: StrictInt
    instruction: StrictStr
    url: StrictStr | None
    source_ids: tuple[StrictStr, ...]


class SchemeValidityResponse(DiscoveryResponseModel):
    effective_from: date | None
    effective_until: date | None
    last_application_date: date | None


class EligibilityCriterionResponse(DiscoveryResponseModel):
    rule_id: StrictStr
    criterion_id: StrictStr
    description: StrictStr
    field: StrictStr
    field_type: FieldType
    operator: RuleOperator
    expected_value: Any
    unit: StrictStr | None
    evaluation_support: EvaluationSupport
    verification_status: RuleVerificationStatus
    effective_from: date | None
    effective_until: date | None
    source_ids: tuple[StrictStr, ...]


class SchemeSourceDetails(DiscoveryResponseModel):
    source_id: StrictStr
    title: StrictStr
    url: StrictStr
    publisher: StrictStr
    source_type: SourceType
    jurisdiction: JurisdictionResponse
    published_at: date | None
    effective_from: date | None
    effective_until: date | None
    retrieved_at: datetime
    last_checked_at: datetime | None
    language: StrictStr | None
    evidence_location: StrictStr | None
    verification_status: SourceVerificationStatus


class SchemeDetailsResponse(DiscoveryResponseModel):
    scheme_id: StrictStr
    name: StrictStr
    official_name: StrictStr | None
    jurisdiction: JurisdictionResponse
    categories: tuple[Category, ...]
    summary: StrictStr
    benefits: tuple[BenefitResponse, ...]
    eligibility_criteria: tuple[EligibilityCriterionResponse, ...]
    missing_rule_ids: tuple[StrictStr, ...]
    required_documents: tuple[DocumentRequirementResponse, ...]
    application_steps: tuple[ApplicationStepResponse, ...]
    official_portal_url: StrictStr | None
    validity: SchemeValidityResponse
    verification_status: SchemeVerificationStatus
    last_verified_at: datetime | None
    sources: tuple[SchemeSourceDetails, ...]
    missing_source_ids: tuple[StrictStr, ...]


def criterion_from_record(rule: EligibilityRuleRecord) -> EligibilityCriterionResponse:
    """Project a canonical rule into the public detail contract."""
    return EligibilityCriterionResponse(
        rule_id=rule.rule_id,
        criterion_id=rule.criterion_id,
        description=rule.description,
        field=rule.field,
        field_type=rule.field_type,
        operator=rule.operator,
        expected_value=rule.expected_value,
        unit=rule.unit,
        evaluation_support=rule.evaluation_support,
        verification_status=rule.verification_status,
        effective_from=rule.effective_from,
        effective_until=rule.effective_until,
        source_ids=tuple(rule.source_ids),
    )


def benefit_from_record(benefit: Benefit) -> BenefitResponse:
    return BenefitResponse(
        description=benefit.description,
        amount=benefit.amount,
        currency=benefit.currency,
        frequency=benefit.frequency,
        source_ids=tuple(benefit.source_ids),
    )


def application_step_from_record(step: ApplicationStep) -> ApplicationStepResponse:
    return ApplicationStepResponse(
        step_number=step.step_number,
        instruction=step.instruction,
        url=step.url,
        source_ids=tuple(step.source_ids),
    )
