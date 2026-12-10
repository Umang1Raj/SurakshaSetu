"""Deterministic evaluation of one validated eligibility rule."""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from app.schemas.knowledge_base import (
    EligibilityRuleRecord,
    EvaluationSupport,
    FieldType,
    RuleOperator,
)


class EvaluationOutcome(StrEnum):
    PASS = "pass"
    FAIL = "fail"
    UNKNOWN = "unknown"


class EvaluationReason(StrEnum):
    CONDITION_PASSED = "condition_passed"
    CONDITION_NOT_SATISFIED = "condition_not_satisfied"
    APPLICANT_FIELD_MISSING = "applicant_field_missing"
    APPLICANT_VALUE_NULL = "applicant_value_null"
    APPLICANT_VALUE_TYPE_MISMATCH = "applicant_value_type_mismatch"
    UNSUPPORTED_RULE = "unsupported_rule"
    INVALID_RULE_INPUT = "invalid_rule_input"


@dataclass(frozen=True, slots=True)
class RuleEvaluationResult:
    """One rule's outcome and provenance, without applicant data."""

    rule_id: str
    scheme_id: str
    criterion_id: str
    outcome: EvaluationOutcome
    reason_code: EvaluationReason
    source_ids: tuple[str, ...]
    rule_version: int


_MISSING = object()
_SCALAR_TYPES = {FieldType.STRING, FieldType.NUMBER, FieldType.INTEGER, FieldType.BOOLEAN}
_ORDERED_OPERATORS = {
    RuleOperator.GREATER_THAN,
    RuleOperator.GREATER_THAN_OR_EQUAL,
    RuleOperator.LESS_THAN,
    RuleOperator.LESS_THAN_OR_EQUAL,
}


def _is_number(value: Any) -> bool:
    return type(value) in {int, float} and (type(value) is int or math.isfinite(value))


def _matches_field_type(value: Any, field_type: FieldType) -> bool:
    if field_type is FieldType.STRING:
        return type(value) is str
    if field_type is FieldType.NUMBER:
        return _is_number(value)
    if field_type is FieldType.INTEGER:
        return type(value) is int
    if field_type is FieldType.BOOLEAN:
        return type(value) is bool
    if field_type is FieldType.STRING_ARRAY:
        return type(value) is list and all(type(item) is str for item in value)
    if field_type is FieldType.NUMBER_ARRAY:
        return type(value) is list and all(_is_number(item) for item in value)
    if field_type is FieldType.INTEGER_ARRAY:
        return type(value) is list and all(type(item) is int for item in value)
    return False


def _expected_value_is_valid(rule: EligibilityRuleRecord) -> bool:
    field_type = rule.field_type
    operator = rule.operator
    expected = rule.expected_value

    if operator in {RuleOperator.EQUALS, RuleOperator.NOT_EQUALS}:
        return field_type in _SCALAR_TYPES and _matches_field_type(expected, field_type)
    if operator in _ORDERED_OPERATORS:
        return (
            field_type in {FieldType.NUMBER, FieldType.INTEGER}
            and _matches_field_type(expected, field_type)
        )
    if operator in {RuleOperator.IN, RuleOperator.NOT_IN}:
        return (
            field_type in _SCALAR_TYPES
            and type(expected) is list
            and bool(expected)
            and all(_matches_field_type(item, field_type) for item in expected)
        )
    if operator is RuleOperator.CONTAINS:
        if field_type is FieldType.STRING:
            return type(expected) is str
        item_types = {
            FieldType.STRING_ARRAY: FieldType.STRING,
            FieldType.NUMBER_ARRAY: FieldType.NUMBER,
            FieldType.INTEGER_ARRAY: FieldType.INTEGER,
        }
        item_type = item_types.get(field_type)
        return item_type is not None and _matches_field_type(expected, item_type)
    if operator is RuleOperator.IS_TRUE:
        return field_type is FieldType.BOOLEAN and expected is True
    if operator is RuleOperator.IS_FALSE:
        return field_type is FieldType.BOOLEAN and expected is False
    return False


def _lookup_field(applicant: dict[str, Any], field: str) -> tuple[Any, EvaluationReason | None]:
    current: Any = applicant
    parts = field.split(".")
    for index, part in enumerate(parts):
        if not isinstance(current, dict):
            return _MISSING, EvaluationReason.APPLICANT_VALUE_TYPE_MISMATCH
        if part not in current:
            return _MISSING, EvaluationReason.APPLICANT_FIELD_MISSING
        current = current[part]
        if current is None and index < len(parts) - 1:
            return None, EvaluationReason.APPLICANT_VALUE_NULL
    if current is None:
        return None, EvaluationReason.APPLICANT_VALUE_NULL
    return current, None


def _result(
    rule: EligibilityRuleRecord,
    outcome: EvaluationOutcome,
    reason: EvaluationReason,
) -> RuleEvaluationResult:
    return RuleEvaluationResult(
        rule_id=rule.rule_id,
        scheme_id=rule.scheme_id,
        criterion_id=rule.criterion_id,
        outcome=outcome,
        reason_code=reason,
        source_ids=tuple(rule.source_ids),
        rule_version=rule.rule_version,
    )


def evaluate_rule(
    rule: EligibilityRuleRecord,
    applicant: dict[str, Any],
) -> RuleEvaluationResult:
    """Evaluate one rule without coercion, side effects, or applicant-value output."""
    if rule.evaluation_support is EvaluationSupport.UNSUPPORTED:
        return _result(rule, EvaluationOutcome.UNKNOWN, EvaluationReason.UNSUPPORTED_RULE)

    if (
        not isinstance(rule.field_type, FieldType)
        or not isinstance(rule.operator, RuleOperator)
        or not isinstance(rule.evaluation_support, EvaluationSupport)
        or not _expected_value_is_valid(rule)
    ):
        return _result(rule, EvaluationOutcome.UNKNOWN, EvaluationReason.INVALID_RULE_INPUT)

    value, lookup_reason = _lookup_field(applicant, rule.field)
    if lookup_reason is not None:
        return _result(rule, EvaluationOutcome.UNKNOWN, lookup_reason)
    if value is _MISSING:
        return _result(
            rule, EvaluationOutcome.UNKNOWN, EvaluationReason.APPLICANT_FIELD_MISSING
        )
    if value is None:
        return _result(rule, EvaluationOutcome.UNKNOWN, EvaluationReason.APPLICANT_VALUE_NULL)
    if not _matches_field_type(value, rule.field_type):
        return _result(
            rule,
            EvaluationOutcome.UNKNOWN,
            EvaluationReason.APPLICANT_VALUE_TYPE_MISMATCH,
        )

    expected = rule.expected_value
    operator = rule.operator
    passed: bool
    if operator is RuleOperator.EQUALS:
        passed = value == expected
    elif operator is RuleOperator.NOT_EQUALS:
        passed = value != expected
    elif operator is RuleOperator.GREATER_THAN:
        passed = value > expected
    elif operator is RuleOperator.GREATER_THAN_OR_EQUAL:
        passed = value >= expected
    elif operator is RuleOperator.LESS_THAN:
        passed = value < expected
    elif operator is RuleOperator.LESS_THAN_OR_EQUAL:
        passed = value <= expected
    elif operator is RuleOperator.IN:
        passed = value in expected
    elif operator is RuleOperator.NOT_IN:
        passed = value not in expected
    elif operator is RuleOperator.CONTAINS:
        if rule.field_type is FieldType.STRING:
            passed = expected in value
        else:
            passed = expected in value
    elif operator is RuleOperator.IS_TRUE:
        passed = value is True
    elif operator is RuleOperator.IS_FALSE:
        passed = value is False
    else:
        return _result(rule, EvaluationOutcome.UNKNOWN, EvaluationReason.INVALID_RULE_INPUT)

    if passed:
        return _result(
            rule, EvaluationOutcome.PASS, EvaluationReason.CONDITION_PASSED
        )
    return _result(
        rule, EvaluationOutcome.FAIL, EvaluationReason.CONDITION_NOT_SATISFIED
    )
