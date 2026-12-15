from enum import StrEnum
from typing import Annotated

from pydantic import AfterValidator, Field, StrictInt, StrictStr, model_validator

from .common import (
    AwareDateTime,
    IsoDate,
    Jurisdiction,
    JurisdictionLevel,
    LanguageTag,
    NonEmptyString,
    NonEmptyUniqueRecordIds,
    RecordId,
    StrictModel,
    UniqueRecordIds,
    UriString,
)
from .policy_inventory import EligibilityPolicyInventory


class Category(StrEnum):
    AGRICULTURE = "agriculture"
    EDUCATION = "education"
    EMPLOYMENT = "employment"
    HEALTH = "health"
    HOUSING = "housing"
    SOCIAL_SECURITY = "social_security"
    FOOD_SECURITY = "food_security"
    PENSION = "pension"
    WOMEN_AND_CHILD = "women_and_child"
    FINANCIAL_INCLUSION = "financial_inclusion"
    ENTREPRENEURSHIP = "entrepreneurship"
    SKILL_DEVELOPMENT = "skill_development"
    DISABILITY = "disability"
    RURAL_DEVELOPMENT = "rural_development"
    OTHER = "other"


class VerificationStatus(StrEnum):
    UNVERIFIED = "unverified"
    IN_REVIEW = "in_review"
    REVIEWED = "reviewed"
    NEEDS_UPDATE = "needs_update"
    CONFLICTING = "conflicting"


class Benefit(StrictModel):
    description: NonEmptyString
    amount: object | None = None
    currency: StrictStr | None = None
    frequency: StrictStr | None = None
    source_ids: NonEmptyUniqueRecordIds

    @model_validator(mode="after")
    def validate_amount_and_currency(self) -> "Benefit":
        if self.amount is not None and type(self.amount) not in {int, float}:
            raise ValueError("amount must be a JSON number or null")
        if self.amount is not None and self.amount < 0:  # type: ignore[operator]
            raise ValueError("amount must be greater than or equal to zero")
        if self.currency is not None and (
            len(self.currency) != 3 or not self.currency.isascii() or not self.currency.isupper() or not self.currency.isalpha()
        ):
            raise ValueError("currency must be a three-letter uppercase code")
        return self


class DocumentRequirement(StrictModel):
    class RequirementType(StrEnum):
        REQUIRED = "required"
        CONDITIONAL = "conditional"
        OPTIONAL = "optional"

    name: NonEmptyString
    requirement_type: RequirementType
    notes: StrictStr | None = None
    source_ids: NonEmptyUniqueRecordIds


class ApplicationStep(StrictModel):
    step_number: StrictInt = Field(ge=1)
    instruction: NonEmptyString
    url: UriString | None = None
    source_ids: NonEmptyUniqueRecordIds


class SchemeValidity(StrictModel):
    effective_from: IsoDate | None = None
    effective_until: IsoDate | None = None
    last_application_date: IsoDate | None = None


NonEmptyTranslation = Annotated[StrictStr, Field(min_length=1)]
def _unique_categories(values: list[Category]) -> list[Category]:
    if len(values) != len(set(values)):
        raise ValueError("categories must be unique")
    return values


UniqueCategories = Annotated[list[Category], AfterValidator(_unique_categories)]


class SchemeRecord(StrictModel):
    scheme_id: RecordId
    name: NonEmptyString
    official_name: StrictStr | None = None
    translations: dict[LanguageTag, NonEmptyTranslation] = Field(default_factory=dict)
    jurisdiction: Jurisdiction
    categories: Annotated[UniqueCategories, Field(min_length=1)]
    summary: NonEmptyString
    benefits: list[Benefit]
    eligibility_rule_ids: UniqueRecordIds
    # Absent in pre-inventory payloads => incomplete, never complete by default.
    policy_inventory: EligibilityPolicyInventory = Field(default_factory=EligibilityPolicyInventory)
    required_documents: list[DocumentRequirement]
    application_steps: list[ApplicationStep]
    official_portal_url: UriString | None = None
    validity: SchemeValidity = Field(default_factory=SchemeValidity)
    source_ids: NonEmptyUniqueRecordIds
    verification_status: VerificationStatus
    last_verified_at: AwareDateTime | None = None
    reviewed_by: StrictStr | None = None
    record_version: StrictInt = Field(ge=1)
    notes: StrictStr | None = None

    @model_validator(mode="after")
    def require_scheme_review_metadata(self) -> "SchemeRecord":
        if self.verification_status is VerificationStatus.REVIEWED:
            if self.last_verified_at is None:
                raise ValueError("reviewed schemes require last_verified_at")
            if self.reviewed_by is None or len(self.reviewed_by) == 0:
                raise ValueError("reviewed schemes require a non-empty reviewed_by")
        return self
