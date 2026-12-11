"""Unit tests for deterministic atomic rule evaluation."""

import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from app.schemas.knowledge_base import EligibilityRuleRecord
from app.schemas.applicant_facts import ApplicantFact, ApplicantFacts
from app.services.eligibility_evaluator import (
    EvaluationOutcome,
    EvaluationReason,
    evaluate_rule,
)

ROOT = Path(__file__).resolve().parents[2]
RULE_FIXTURE = (
    ROOT
    / "knowledge-base"
    / "examples"
    / "synthetic"
    / "eligibility-rules"
    / "RULE-KA-0001.json"
)


def make_rule(
    *,
    operator: str = "greater_than_or_equal",
    field_type: str = "integer",
    expected_value: Any = 18,
    field: str = "applicant.age_years",
    evaluation_support: str = "supported",
    **updates: Any,
) -> EligibilityRuleRecord:
    """Use the fixture for required canonical metadata, then set test inputs."""
    data = json.loads(RULE_FIXTURE.read_text(encoding="utf-8"))
    data.update(
        operator=operator,
        field_type=field_type,
        expected_value=expected_value,
        field=field,
        evaluation_support=evaluation_support,
        minimum_evidence_level="self_declared",
    )
    data.update(updates)
    return EligibilityRuleRecord.model_validate(data)


@pytest.mark.parametrize(
    ("operator", "field_type", "expected", "passing", "failing"),
    [
        ("equals", "string", "red", "red", "blue"),
        ("not_equals", "integer", 18, 19, 18),
        ("greater_than", "integer", 18, 19, 18),
        ("greater_than_or_equal", "number", 18.5, 18.5, 18),
        ("less_than", "number", 18.5, 18, 18.5),
        ("less_than_or_equal", "integer", 18, 18, 19),
        ("in", "string", ["red", "blue"], "blue", "green"),
        ("not_in", "integer", [1, 2], 3, 2),
        ("contains", "string", "abc", "xabcx", "xyz"),
        ("contains", "string_array", "abc", ["x", "abc"], ["x"]),
        ("contains", "number_array", 2.5, [1, 2.5], [1, 2]),
        ("contains", "integer_array", 2, [1, 2], [1, 3]),
        ("is_true", "boolean", True, True, False),
        ("is_false", "boolean", False, False, True),
    ],
)
def test_every_supported_operator_has_pass_and_fail_outcomes(
    operator: str,
    field_type: str,
    expected: Any,
    passing: Any,
    failing: Any,
) -> None:
    rule = make_rule(operator=operator, field_type=field_type, expected_value=expected)
    assert evaluate_rule(rule, {"applicant": {"age_years": passing}}).outcome is EvaluationOutcome.PASS
    assert evaluate_rule(rule, {"applicant": {"age_years": failing}}).outcome is EvaluationOutcome.FAIL


@pytest.mark.parametrize(
    ("field_type", "value"),
    [
        ("integer", True),
        ("integer", 18.0),
        ("number", True),
        ("number", "18"),
        ("boolean", 1),
        ("string", 18),
        ("number", math.inf),
        ("number", math.nan),
    ],
)
def test_scalar_type_mismatches_return_unknown_without_coercion(
    field_type: str, value: Any
) -> None:
    expected = {
        "string": "18",
        "number": 18,
        "integer": 18,
        "boolean": True,
    }[field_type]
    rule = make_rule(operator="equals", field_type=field_type, expected_value=expected)
    result = evaluate_rule(rule, {"applicant": {"age_years": value}})
    assert result.outcome is EvaluationOutcome.UNKNOWN
    assert result.reason_code is EvaluationReason.APPLICANT_VALUE_TYPE_MISMATCH


@pytest.mark.parametrize(
    ("field_type", "value"),
    [
        ("string_array", ["a", 1]),
        ("number_array", [1, True]),
        ("integer_array", [1, 2.0]),
        ("string_array", "not-a-list"),
        ("number_array", (1, 2)),
        ("integer_array", [False]),
    ],
)
def test_invalid_array_values_and_elements_return_unknown(
    field_type: str, value: Any
) -> None:
    element_type, expected = {
        "string_array": ("string_array", "a"),
        "number_array": ("number_array", 1),
        "integer_array": ("integer_array", 1),
    }[field_type]
    rule = make_rule(operator="contains", field_type=element_type, expected_value=expected)
    result = evaluate_rule(rule, {"applicant": {"age_years": value}})
    assert result.outcome is EvaluationOutcome.UNKNOWN
    assert result.reason_code is EvaluationReason.APPLICANT_VALUE_TYPE_MISMATCH


def test_missing_null_and_wrong_nested_values_are_unknown() -> None:
    rule = make_rule()
    missing = evaluate_rule(rule, {"applicant": {}})
    assert missing.outcome is EvaluationOutcome.UNKNOWN
    assert missing.reason_code is EvaluationReason.APPLICANT_FIELD_MISSING

    null_value = evaluate_rule(rule, {"applicant": {"age_years": None}})
    assert null_value.outcome is EvaluationOutcome.UNKNOWN
    assert null_value.reason_code is EvaluationReason.APPLICANT_VALUE_NULL

    null_parent = evaluate_rule(rule, {"applicant": None})
    assert null_parent.outcome is EvaluationOutcome.UNKNOWN
    assert null_parent.reason_code is EvaluationReason.APPLICANT_VALUE_NULL

    wrong_parent = evaluate_rule(rule, {"applicant": "not-an-object"})
    assert wrong_parent.outcome is EvaluationOutcome.UNKNOWN
    assert wrong_parent.reason_code is EvaluationReason.APPLICANT_VALUE_TYPE_MISMATCH


@pytest.mark.parametrize("operator,field_type,expected", [
    ("not_equals", "integer", 18),
    ("not_in", "string", ["red", "blue"]),
])
def test_negative_operators_do_not_pass_missing_values(
    operator: str, field_type: str, expected: Any
) -> None:
    rule = make_rule(operator=operator, field_type=field_type, expected_value=expected)
    result = evaluate_rule(rule, {})
    assert result.outcome is EvaluationOutcome.UNKNOWN
    assert result.reason_code is EvaluationReason.APPLICANT_FIELD_MISSING


def test_unsupported_rule_returns_unknown() -> None:
    rule = make_rule(
        evaluation_support="unsupported",
        unsupported_reason="Condition needs human review.",
    )
    result = evaluate_rule(rule, {"applicant": {"age_years": 100}})
    assert result.outcome is EvaluationOutcome.UNKNOWN
    assert result.reason_code is EvaluationReason.UNSUPPORTED_RULE


def test_dotted_dictionary_lookup_and_result_provenance() -> None:
    rule = make_rule(
        rule_version=7,
        criterion_id="minimum_age",
        source_ids=["SRC-ONE", "SRC-TWO"],
    )
    result = evaluate_rule(rule, {"applicant": {"age_years": 21}})
    assert result.outcome is EvaluationOutcome.PASS
    assert result.rule_id == rule.rule_id
    assert result.scheme_id == rule.scheme_id
    assert result.criterion_id == "minimum_age"
    assert result.source_ids == ("SRC-ONE", "SRC-TWO")
    assert result.rule_version == 7
    assert result.authoritative is False


def test_invalid_rule_input_is_unknown_without_echoing_values() -> None:
    rule = make_rule().model_copy(update={"expected_value": "sentinel-content"})
    result = evaluate_rule(rule, {"applicant": {"age_years": 18}})
    assert result.outcome is EvaluationOutcome.UNKNOWN
    assert result.reason_code is EvaluationReason.INVALID_RULE_INPUT
    assert "sentinel-content" not in repr(result)


def test_result_never_contains_applicant_values_and_is_deterministic() -> None:
    rule = make_rule()
    applicant = {"applicant": {"age_years": "sentinel-content"}}
    first = evaluate_rule(rule, applicant)
    second = evaluate_rule(rule, applicant)

    assert first == second
    assert first.outcome is EvaluationOutcome.UNKNOWN
    assert first.reason_code is EvaluationReason.APPLICANT_VALUE_TYPE_MISMATCH
    assert "sentinel-content" not in repr(first)
    assert not hasattr(first, "applicant_value")


def test_self_declared_fact_cannot_satisfy_official_rule():
    rule = make_rule(minimum_evidence_level="officially_verified", fact_max_age_days=30)
    result = evaluate_rule(rule, {"applicant": {"age_years": 25}})
    assert result.outcome is EvaluationOutcome.UNKNOWN
    assert result.reason_code is EvaluationReason.FACT_EVIDENCE_INSUFFICIENT


@pytest.mark.parametrize("provenance", ["document_supported", "officially_verified"])
def test_verified_fact_with_sufficient_provenance_passes(provenance: str):
    rule = make_rule(minimum_evidence_level=provenance, fact_max_age_days=30)
    now = datetime(2026, 6, 15, tzinfo=timezone.utc)
    facts = ApplicantFacts(facts={"age_years": ApplicantFact(
        fact_id="age_years", value=25, provenance=provenance, verification_status="verified",
        evidence_reference="evidence:record-1", verified_at=now - timedelta(days=1), verified_by="trusted-verifier",
    )})
    assert evaluate_rule(rule, facts, evaluated_at=now).outcome is EvaluationOutcome.PASS


def test_stale_fact_returns_unknown():
    rule = make_rule(minimum_evidence_level="officially_verified", fact_max_age_days=2)
    now = datetime(2026, 6, 15, tzinfo=timezone.utc)
    facts = ApplicantFacts(facts={"age_years": ApplicantFact(
        fact_id="age_years", value=25, provenance="officially_verified", verification_status="verified",
        evidence_reference="evidence:record-1", verified_at=now - timedelta(days=3), verified_by="trusted-verifier",
    )})
    result = evaluate_rule(rule, facts, evaluated_at=now)
    assert result.outcome is EvaluationOutcome.UNKNOWN
    assert result.reason_code is EvaluationReason.FACT_EVIDENCE_STALE


def test_missing_fact_freshness_policy_fails_closed():
    rule = make_rule(minimum_evidence_level="officially_verified", fact_max_age_days=None)
    now = datetime(2026, 6, 15, tzinfo=timezone.utc)
    facts = ApplicantFacts(facts={"age_years": ApplicantFact(
        fact_id="age_years", value=25, provenance="officially_verified", verification_status="verified",
        evidence_reference="evidence:record-1", verified_at=now, verified_by="trusted-verifier",
    )})
    result = evaluate_rule(rule, facts, evaluated_at=now)
    assert result.outcome is EvaluationOutcome.UNKNOWN
    assert result.reason_code is EvaluationReason.FACT_EVIDENCE_POLICY_MISSING


def test_invalid_evidence_reference_is_rejected():
    with pytest.raises(Exception):
        ApplicantFact(
            fact_id="age_years", value=25, provenance="officially_verified",
            verification_status="verified", evidence_reference="not-a-canonical-evidence-reference",
            verified_at=datetime(2026, 6, 15, tzinfo=timezone.utc), verified_by="trusted-verifier",
        )


def test_nested_fact_paths_remain_supported_and_null_parent_is_unknown():
    rule = make_rule(field="applicant.address.city", field_type="string", operator="equals", expected_value="Delhi")
    passed = evaluate_rule(rule, {"applicant": {"address": {"city": "Delhi"}}})
    assert passed.outcome is EvaluationOutcome.PASS
    null_parent = evaluate_rule(rule, {"applicant": {"address": None}})
    assert null_parent.outcome is EvaluationOutcome.UNKNOWN
    assert null_parent.reason_code is EvaluationReason.APPLICANT_VALUE_NULL
