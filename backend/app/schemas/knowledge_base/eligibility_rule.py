from enum import StrEnum
from typing import Any

from pydantic import Field, StrictInt, StrictStr, model_validator

from .common import (
    AwareDateTime,
    ApplicantFieldName,
    CriterionId,
    GroupId,
    IsoDate,
    NonEmptyString,
    NonEmptyUniqueRecordIds,
    RecordId,
    StrictModel,
)
from .policy_inventory import PolicyScope


class GroupOperator(StrEnum):
    ALL_OF = "all_of"
    ANY_OF = "any_of"


class FieldType(StrEnum):
    STRING = "string"
    NUMBER = "number"
    INTEGER = "integer"
    BOOLEAN = "boolean"
    STRING_ARRAY = "string_array"
    NUMBER_ARRAY = "number_array"
    INTEGER_ARRAY = "integer_array"


class RuleOperator(StrEnum):
    EQUALS = "equals"
    NOT_EQUALS = "not_equals"
    GREATER_THAN = "greater_than"
    GREATER_THAN_OR_EQUAL = "greater_than_or_equal"
    LESS_THAN = "less_than"
    LESS_THAN_OR_EQUAL = "less_than_or_equal"
    IN = "in"
    NOT_IN = "not_in"
    CONTAINS = "contains"
    IS_TRUE = "is_true"
    IS_FALSE = "is_false"


class EvaluationSupport(StrEnum):
    SUPPORTED = "supported"
    UNSUPPORTED = "unsupported"


class MinimumEvidenceLevel(StrEnum):
    SELF_DECLARED = "self_declared"
    DOCUMENT_SUPPORTED = "document_supported"
    OFFICIALLY_VERIFIED = "officially_verified"


class VerificationStatus(StrEnum):
    UNVERIFIED = "unverified"
    IN_REVIEW = "in_review"
    REVIEWED = "reviewed"
    NEEDS_UPDATE = "needs_update"
    CONFLICTING = "conflicting"


def _is_scalar_of_type(value: Any, field_type: FieldType) -> bool:
    if field_type is FieldType.STRING:
        return type(value) is str
    if field_type is FieldType.NUMBER:
        return type(value) in {int, float}
    if field_type is FieldType.INTEGER:
        return type(value) is int
    if field_type is FieldType.BOOLEAN:
        return type(value) is bool
    return False


class EligibilityRuleRecord(StrictModel):
    rule_id: RecordId
    scheme_id: RecordId
    group_id: GroupId
    group_operator: GroupOperator
    criterion_id: CriterionId
    policy_scope: PolicyScope = PolicyScope.SCHEME_WIDE
    description: NonEmptyString
    field: ApplicantFieldName
    field_type: FieldType
    operator: RuleOperator
    expected_value: Any
    unit: StrictStr | None = None
    evaluation_support: EvaluationSupport
    # Legacy rules default to the strongest level so adding this contract cannot
    # silently make an existing rule accept weaker applicant evidence.
    minimum_evidence_level: MinimumEvidenceLevel = MinimumEvidenceLevel.OFFICIALLY_VERIFIED
    fact_max_age_days: StrictInt | None = Field(default=None, ge=1)
    unsupported_reason: StrictStr | None = None
    effective_from: IsoDate | None = None
    effective_until: IsoDate | None = None
    source_ids: NonEmptyUniqueRecordIds
    verification_status: VerificationStatus
    reviewed_at: AwareDateTime | None
    reviewed_by: StrictStr | None
    rule_version: StrictInt
    notes: StrictStr | None = None

    @model_validator(mode="after")
    def validate_rule_contract(self) -> "EligibilityRuleRecord":
        if self.rule_version < 1:
            raise ValueError("rule_version must be an integer greater than or equal to 1")

        if self.evaluation_support is EvaluationSupport.UNSUPPORTED and (
            self.unsupported_reason is None or len(self.unsupported_reason) == 0
        ):
            raise ValueError("unsupported rules require a non-empty unsupported_reason")

        if self.verification_status is VerificationStatus.REVIEWED:
            if self.reviewed_at is None:
                raise ValueError("reviewed rules require reviewed_at")
            if self.reviewed_by is None or len(self.reviewed_by) == 0:
                raise ValueError("reviewed rules require a non-empty reviewed_by")

        self._validate_operator_value()
        return self

    def _validate_operator_value(self) -> None:
        field_type = self.field_type
        operator = self.operator
        expected = self.expected_value
        scalar_field_types = {
            FieldType.STRING,
            FieldType.NUMBER,
            FieldType.INTEGER,
            FieldType.BOOLEAN,
        }

        if operator in {RuleOperator.EQUALS, RuleOperator.NOT_EQUALS}:
            valid = field_type in scalar_field_types and _is_scalar_of_type(expected, field_type)
        elif operator in {
            RuleOperator.GREATER_THAN,
            RuleOperator.GREATER_THAN_OR_EQUAL,
            RuleOperator.LESS_THAN,
            RuleOperator.LESS_THAN_OR_EQUAL,
        }:
            valid = field_type in {FieldType.NUMBER, FieldType.INTEGER} and _is_scalar_of_type(expected, field_type)
        elif operator in {RuleOperator.IN, RuleOperator.NOT_IN}:
            valid = (
                field_type in scalar_field_types
                and type(expected) is list
                and len(expected) > 0
                and all(_is_scalar_of_type(item, field_type) for item in expected)
            )
        elif operator is RuleOperator.CONTAINS:
            if field_type is FieldType.STRING:
                valid = type(expected) is str
            else:
                array_item_type = {
                    FieldType.STRING_ARRAY: FieldType.STRING,
                    FieldType.NUMBER_ARRAY: FieldType.NUMBER,
                    FieldType.INTEGER_ARRAY: FieldType.INTEGER,
                }.get(field_type)
                valid = array_item_type is not None and _is_scalar_of_type(expected, array_item_type)
        elif operator is RuleOperator.IS_TRUE:
            valid = field_type is FieldType.BOOLEAN and expected is True
        elif operator is RuleOperator.IS_FALSE:
            valid = field_type is FieldType.BOOLEAN and expected is False
        else:
            valid = False

        if not valid:
            raise ValueError(
                "incompatible operator, field_type, and expected_value: "
                f"{operator.value}, {field_type.value}, {expected!r}"
            )
