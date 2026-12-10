"""Tests for deterministic group and scheme rule aggregation."""

import json
from pathlib import Path
from typing import Any

import pytest

from app.schemas.knowledge_base import (
    EligibilityRuleRecord,
    GroupOperator,
    SchemeRecord,
)
from app.services.eligibility_aggregator import (
    GroupEvaluationReason,
    SchemeEvaluationReason,
    evaluate_group,
    evaluate_scheme,
)
from app.services.eligibility_evaluator import EvaluationOutcome

ROOT = Path(__file__).resolve().parents[2]
SYNTHETIC = ROOT / "knowledge-base" / "examples" / "synthetic"
SCHEME_FIXTURE = SYNTHETIC / "schemes" / "SCH-KA-0001.json"
RULE_FIXTURE = SYNTHETIC / "eligibility-rules" / "RULE-KA-0001.json"


def make_rule(
    rule_id: str,
    *,
    scheme_id: str = "SCH-KA-0001",
    group_id: str = "GROUP_ONE",
    group_operator: str = "all_of",
    field: str = "value",
    expected_value: Any = 10,
    rule_version: int = 1,
) -> EligibilityRuleRecord:
    record = json.loads(RULE_FIXTURE.read_text(encoding="utf-8"))
    record.update(
        rule_id=rule_id,
        scheme_id=scheme_id,
        group_id=group_id,
        group_operator=group_operator,
        criterion_id=f"criterion_{rule_id.lower().replace('-', '_')}",
        field=field,
        field_type="integer",
        operator="equals",
        expected_value=expected_value,
        source_ids=["SRC-KA-0001"],
        rule_version=rule_version,
    )
    return EligibilityRuleRecord.model_validate(record)


def make_scheme(rule_ids: list[str]) -> SchemeRecord:
    record = json.loads(SCHEME_FIXTURE.read_text(encoding="utf-8"))
    record["eligibility_rule_ids"] = rule_ids
    return SchemeRecord.model_validate(record)


def test_all_of_truth_table() -> None:
    rules = [make_rule("RULE-T01", field="first"), make_rule("RULE-T02", field="second")]
    cases = [
        ({"first": 10, "second": 10}, EvaluationOutcome.PASS, GroupEvaluationReason.ALL_CONDITIONS_PASSED),
        ({"first": 0, "second": 10}, EvaluationOutcome.FAIL, GroupEvaluationReason.A_CONDITION_FAILED),
        ({"first": 10}, EvaluationOutcome.UNKNOWN, GroupEvaluationReason.A_CONDITION_REMAINED_UNKNOWN),
        ({"first": 0}, EvaluationOutcome.FAIL, GroupEvaluationReason.A_CONDITION_FAILED),
    ]
    for applicant, outcome, reason in cases:
        result = evaluate_group("SCH-KA-0001", "GROUP_ONE", GroupOperator.ALL_OF, rules, applicant)
        assert result.outcome is outcome
        assert result.reason_code is reason


def test_any_of_truth_table() -> None:
    rules = [
        make_rule("RULE-T01", group_operator="any_of", field="first"),
        make_rule("RULE-T02", group_operator="any_of", field="second"),
    ]
    cases = [
        ({"first": 10, "second": 0}, EvaluationOutcome.PASS, GroupEvaluationReason.AT_LEAST_ONE_CONDITION_PASSED),
        ({"first": 0, "second": 0}, EvaluationOutcome.FAIL, GroupEvaluationReason.ALL_CONDITIONS_FAILED),
        ({"first": 0}, EvaluationOutcome.UNKNOWN, GroupEvaluationReason.A_CONDITION_REMAINED_UNKNOWN),
        ({"first": 10}, EvaluationOutcome.PASS, GroupEvaluationReason.AT_LEAST_ONE_CONDITION_PASSED),
    ]
    for applicant, outcome, reason in cases:
        result = evaluate_group("SCH-KA-0001", "GROUP_ONE", GroupOperator.ANY_OF, rules, applicant)
        assert result.outcome is outcome
        assert result.reason_code is reason

    only_unknown = evaluate_group(
        "SCH-KA-0001",
        "GROUP_ONE",
        GroupOperator.ANY_OF,
        rules[:1],
        {},
    )
    assert only_unknown.outcome is EvaluationOutcome.UNKNOWN
    assert only_unknown.reason_code is GroupEvaluationReason.A_CONDITION_REMAINED_UNKNOWN


def test_empty_group_is_unknown_and_has_stable_reason() -> None:
    result = evaluate_group("SCH-KA-0001", "GROUP_ONE", GroupOperator.ALL_OF, [], {})
    assert result.outcome is EvaluationOutcome.UNKNOWN
    assert result.reason_code is GroupEvaluationReason.INVALID_GROUP_DEFINITION
    assert result.condition_results == ()


@pytest.mark.parametrize(
    "rules",
    [
        [make_rule("RULE-T01"), make_rule("RULE-T02", scheme_id="SCH-KA-0002")],
        [make_rule("RULE-T01"), make_rule("RULE-T02", group_id="GROUP_TWO")],
        [
            make_rule("RULE-T01", group_operator="all_of"),
            make_rule("RULE-T02", group_operator="any_of"),
        ],
        [make_rule("RULE-T01"), make_rule("RULE-T01")],
    ],
    ids=["mixed_scheme", "mixed_group", "mixed_operator", "duplicate_rule"],
)
def test_invalid_group_definitions_return_unknown(
    rules: list[EligibilityRuleRecord],
) -> None:
    result = evaluate_group("SCH-KA-0001", "GROUP_ONE", GroupOperator.ALL_OF, rules, {"value": 10})
    assert result.outcome is EvaluationOutcome.UNKNOWN
    assert result.reason_code is GroupEvaluationReason.INVALID_GROUP_DEFINITION
    assert len(result.condition_results) == len(rules)


def _scheme_case_rules() -> list[EligibilityRuleRecord]:
    return [
        make_rule("RULE-T01", group_id="GROUP_AGE", field="age"),
        make_rule(
            "RULE-T02",
            group_id="GROUP_RESIDENCY",
            group_operator="any_of",
            field="residency",
        ),
    ]


@pytest.mark.parametrize(
    ("applicant", "outcome", "reason"),
    [
        ({"age": 10, "residency": 10}, EvaluationOutcome.PASS, SchemeEvaluationReason.ALL_GROUPS_PASSED),
        ({"age": 0, "residency": 10}, EvaluationOutcome.FAIL, SchemeEvaluationReason.A_GROUP_FAILED),
        ({"residency": 10}, EvaluationOutcome.UNKNOWN, SchemeEvaluationReason.A_GROUP_REMAINED_UNKNOWN),
        ({"age": 0}, EvaluationOutcome.FAIL, SchemeEvaluationReason.A_GROUP_FAILED),
    ],
)
def test_scheme_uses_and_semantics_with_unknown_precedence(
    applicant: dict[str, Any],
    outcome: EvaluationOutcome,
    reason: SchemeEvaluationReason,
) -> None:
    rules = _scheme_case_rules()
    result = evaluate_scheme(make_scheme([rule.rule_id for rule in rules]), rules, applicant)
    assert result.outcome is outcome
    assert result.reason_code is reason


@pytest.mark.parametrize(
    ("rule_ids", "rules", "reason"),
    [
        ([], [make_rule("RULE-T01")], SchemeEvaluationReason.NO_ELIGIBILITY_RULES_DEFINED),
        (["RULE-T01"], [], SchemeEvaluationReason.NO_ELIGIBILITY_RULES_DEFINED),
        (["RULE-T01", "RULE-T02"], [make_rule("RULE-T01")], SchemeEvaluationReason.INCOMPLETE_OR_INVALID_RULE_SET),
        (["RULE-T01"], [make_rule("RULE-T01"), make_rule("RULE-T02")], SchemeEvaluationReason.INCOMPLETE_OR_INVALID_RULE_SET),
        (["RULE-T01"], [make_rule("RULE-T01"), make_rule("RULE-T01")], SchemeEvaluationReason.INCOMPLETE_OR_INVALID_RULE_SET),
        (["RULE-T01"], [make_rule("RULE-T01", scheme_id="SCH-KA-0002")], SchemeEvaluationReason.INCOMPLETE_OR_INVALID_RULE_SET),
    ],
    ids=["empty_ids", "no_loaded_rules", "missing", "extra", "duplicate", "wrong_scheme"],
)
def test_scheme_rejects_empty_or_incomplete_rule_sets(
    rule_ids: list[str],
    rules: list[EligibilityRuleRecord],
    reason: SchemeEvaluationReason,
) -> None:
    result = evaluate_scheme(make_scheme(rule_ids), rules, {})
    assert result.outcome is EvaluationOutcome.UNKNOWN
    assert result.reason_code is reason
    assert result.group_results == ()


def test_scheme_result_provenance_and_ordering_are_deterministic() -> None:
    later = make_rule(
        "RULE-T02",
        group_id="GROUP_Z",
        group_operator="any_of",
        field="later",
        rule_version=4,
    )
    earlier = make_rule("RULE-T01", group_id="GROUP_A", field="earlier", rule_version=3)
    scheme = make_scheme([later.rule_id, earlier.rule_id])
    applicant = {"earlier": 10, "later": 10, "private": "sentinel-content"}

    first = evaluate_scheme(scheme, [later, earlier], applicant)
    second = evaluate_scheme(scheme, [earlier, later], applicant)

    assert first == second
    assert first.scheme_id == scheme.scheme_id
    assert [group.group_id for group in first.group_results] == ["GROUP_A", "GROUP_Z"]
    condition = first.group_results[0].condition_results[0]
    assert condition.rule_id == earlier.rule_id
    assert condition.criterion_id == earlier.criterion_id
    assert condition.source_ids == tuple(earlier.source_ids)
    assert condition.rule_version == 3
    assert "sentinel-content" not in repr(first)


def test_condition_results_are_sorted_by_rule_id() -> None:
    rules = [
        make_rule("RULE-T02", field="second"),
        make_rule("RULE-T01", field="first"),
    ]
    result = evaluate_group(
        "SCH-KA-0001",
        "GROUP_ONE",
        GroupOperator.ALL_OF,
        rules,
        {"first": 10, "second": 10},
    )
    assert [condition.rule_id for condition in result.condition_results] == [
        "RULE-T01",
        "RULE-T02",
    ]
