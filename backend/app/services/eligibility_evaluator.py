"""Deterministic evaluation of one validated eligibility rule."""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum
from datetime import datetime
from typing import Any

from app.schemas.knowledge_base import (
    EligibilityRuleRecord,
    EvaluationSupport,
    FieldType,
    RuleOperator,
    MinimumEvidenceLevel,
)
from app.schemas.applicant_facts import (
    ApplicantFact,
    ApplicantFacts,
    FactProvenance,
    FactVerificationStatus,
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
    FACT_EVIDENCE_INSUFFICIENT = "fact_evidence_insufficient"
    FACT_EVIDENCE_MISSING = "fact_evidence_missing"
    FACT_EVIDENCE_STALE = "fact_evidence_stale"
    FACT_EVIDENCE_POLICY_MISSING = "fact_evidence_policy_missing"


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
    authoritative: bool = False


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


def _as_facts(applicant: ApplicantFacts | dict[str, Any]) -> ApplicantFacts:
    if isinstance(applicant, ApplicantFacts):
        return applicant
    # Compatibility for direct computational calls: legacy values are always
    # self-declared and can never meet evidence-dependent rules.
    facts: dict[str, ApplicantFact] = {}
    values = applicant.get("applicant", applicant) if isinstance(applicant.get("applicant"), dict) else applicant

    def add_value(key: str, value: Any) -> None:
        if isinstance(value, dict):
            for child, nested in value.items():
                add_value(f"{key}.{child}" if key else child, nested)
            return
        facts[key] = ApplicantFact(
            fact_id=key,
            value=value,
            provenance=FactProvenance.SELF_DECLARED,
            verification_status=FactVerificationStatus.UNVERIFIED,
        )
    for key, value in values.items():
        add_value(key, value)
    return ApplicantFacts(facts=facts)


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
    applicant: ApplicantFacts | dict[str, Any],
    *,
    evaluated_at: datetime | None = None,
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

    if isinstance(applicant, dict) and "applicant" in applicant and not isinstance(applicant["applicant"], dict):
        reason = EvaluationReason.APPLICANT_VALUE_NULL if applicant["applicant"] is None else EvaluationReason.APPLICANT_VALUE_TYPE_MISMATCH
        return _result(rule, EvaluationOutcome.UNKNOWN, reason)

    if not isinstance(applicant, ApplicantFacts) and not isinstance(applicant, dict):
        return _result(rule, EvaluationOutcome.UNKNOWN, EvaluationReason.APPLICANT_VALUE_TYPE_MISMATCH)
    facts = _as_facts(applicant)
    fact_id = rule.field.removeprefix("applicant.")
    fact = facts.facts.get(fact_id)
    if fact is None:
        parts = fact_id.split(".")
        for index in range(1, len(parts)):
            parent = facts.facts.get(".".join(parts[:index]))
            if parent is not None and parent.value is None:
                return _result(rule, EvaluationOutcome.UNKNOWN, EvaluationReason.APPLICANT_VALUE_NULL)
        return _result(rule, EvaluationOutcome.UNKNOWN, EvaluationReason.APPLICANT_FIELD_MISSING)
    if fact.fact_id != fact_id:
        return _result(rule, EvaluationOutcome.UNKNOWN, EvaluationReason.FACT_EVIDENCE_MISSING)
    if fact.value is None:
        return _result(rule, EvaluationOutcome.UNKNOWN, EvaluationReason.APPLICANT_VALUE_NULL)
    levels = {
        FactProvenance.SELF_DECLARED: 0,
        FactProvenance.DOCUMENT_SUPPORTED: 1,
        FactProvenance.OFFICIALLY_VERIFIED: 2,
    }
    required_level = {
        MinimumEvidenceLevel.SELF_DECLARED: 0,
        MinimumEvidenceLevel.DOCUMENT_SUPPORTED: 1,
        MinimumEvidenceLevel.OFFICIALLY_VERIFIED: 2,
    }.get(rule.minimum_evidence_level)
    if required_level is None or levels[fact.provenance] < required_level:
        return _result(rule, EvaluationOutcome.UNKNOWN, EvaluationReason.FACT_EVIDENCE_INSUFFICIENT)
    if fact.provenance is not FactProvenance.SELF_DECLARED:
        if (
            fact.verification_status is not FactVerificationStatus.VERIFIED
            or not fact.evidence_reference
            or not fact.evidence_reference.strip()
            or fact.verified_at is None
            or not fact.verified_by
            or not fact.verified_by.strip()
        ):
            return _result(rule, EvaluationOutcome.UNKNOWN, EvaluationReason.FACT_EVIDENCE_MISSING)
        if rule.fact_max_age_days is None:
            return _result(rule, EvaluationOutcome.UNKNOWN, EvaluationReason.FACT_EVIDENCE_POLICY_MISSING)
        now = evaluated_at
        if now is None:
            return _result(rule, EvaluationOutcome.UNKNOWN, EvaluationReason.FACT_EVIDENCE_MISSING)
        if now.tzinfo is None or now.utcoffset() is None:
            return _result(rule, EvaluationOutcome.UNKNOWN, EvaluationReason.FACT_EVIDENCE_MISSING)
        if fact.verified_at > now:
            return _result(rule, EvaluationOutcome.UNKNOWN, EvaluationReason.FACT_EVIDENCE_MISSING)
        if (now - fact.verified_at).total_seconds() > rule.fact_max_age_days * 86400:
            return _result(rule, EvaluationOutcome.UNKNOWN, EvaluationReason.FACT_EVIDENCE_STALE)
    value = fact.value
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
