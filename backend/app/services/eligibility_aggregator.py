"""Boolean aggregation of atomic eligibility rules into groups and schemes.

These functions aggregate rule outcomes only. Their results do not apply the
scheme/rule review, source verification, freshness, or effective-date gates and
must not be treated as authoritative eligibility decisions.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Sequence
from datetime import datetime

from app.schemas.knowledge_base import (
    EligibilityRuleRecord,
    GroupOperator,
    SchemeRecord,
)
from app.schemas.applicant_facts import ApplicantFacts

from .eligibility_evaluator import (
    EvaluationOutcome,
    RuleEvaluationResult,
    evaluate_rule,
)


class GroupEvaluationReason(StrEnum):
    ALL_CONDITIONS_PASSED = "all_conditions_passed"
    A_CONDITION_FAILED = "a_condition_failed"
    A_CONDITION_REMAINED_UNKNOWN = "a_condition_remained_unknown"
    AT_LEAST_ONE_CONDITION_PASSED = "at_least_one_condition_passed"
    ALL_CONDITIONS_FAILED = "all_conditions_failed"
    INVALID_GROUP_DEFINITION = "invalid_group_definition"
    INVALID_GROUP_OPERATOR = "invalid_group_operator"


class SchemeEvaluationReason(StrEnum):
    ALL_GROUPS_PASSED = "all_groups_passed"
    A_GROUP_FAILED = "a_group_failed"
    A_GROUP_REMAINED_UNKNOWN = "a_group_remained_unknown"
    NO_ELIGIBILITY_RULES_DEFINED = "no_eligibility_rules_defined"
    INCOMPLETE_OR_INVALID_RULE_SET = "incomplete_or_invalid_rule_set"


@dataclass(frozen=True, slots=True)
class GroupEvaluationResult:
    scheme_id: str
    group_id: str
    group_operator: GroupOperator
    outcome: EvaluationOutcome
    reason_code: GroupEvaluationReason
    condition_results: tuple[RuleEvaluationResult, ...]
    authoritative: bool = False


@dataclass(frozen=True, slots=True)
class SchemeEvaluationResult:
    scheme_id: str
    outcome: EvaluationOutcome
    reason_code: SchemeEvaluationReason
    group_results: tuple[GroupEvaluationResult, ...]
    authoritative: bool = False


def _condition_sort_key(result: RuleEvaluationResult) -> tuple[Any, ...]:
    return (
        result.rule_id,
        result.criterion_id,
        result.source_ids,
        result.rule_version,
        result.outcome.value,
        result.reason_code.value,
    )


def _is_valid_group_operator(group_operator: Any) -> bool:
    return isinstance(group_operator, GroupOperator) and group_operator in (
        GroupOperator.ALL_OF,
        GroupOperator.ANY_OF,
    )


def evaluate_group(
    scheme_id: str,
    group_id: str,
    group_operator: GroupOperator,
    rules: Sequence[EligibilityRuleRecord],
    applicant: ApplicantFacts | dict[str, Any],
    *,
    evaluated_at: datetime | None = None,
) -> GroupEvaluationResult:
    """Evaluate all atomic conditions in one group using three-state logic."""
    if not _is_valid_group_operator(group_operator) or any(
        not _is_valid_group_operator(rule.group_operator) for rule in rules
    ):
        return GroupEvaluationResult(
            scheme_id=scheme_id,
            group_id=group_id,
            group_operator=group_operator,
            outcome=EvaluationOutcome.UNKNOWN,
            reason_code=GroupEvaluationReason.INVALID_GROUP_OPERATOR,
            condition_results=(),
        )

    ordered_rules = sorted(rules, key=lambda rule: rule.rule_id)
    condition_results = tuple(
        sorted(
            (evaluate_rule(rule, applicant, evaluated_at=evaluated_at) for rule in ordered_rules),
            key=_condition_sort_key,
        )
    )
    rule_ids = [rule.rule_id for rule in ordered_rules]
    valid_definition = (
        bool(ordered_rules)
        and len(rule_ids) == len(set(rule_ids))
        and all(
            rule.scheme_id == scheme_id
            and rule.group_id == group_id
            and rule.group_operator is group_operator
            and rule.criterion_id == ordered_rules[0].criterion_id
            and rule.policy_scope is ordered_rules[0].policy_scope
            for rule in ordered_rules
        )
    )

    if not valid_definition:
        return GroupEvaluationResult(
            scheme_id=scheme_id,
            group_id=group_id,
            group_operator=group_operator,
            outcome=EvaluationOutcome.UNKNOWN,
            reason_code=GroupEvaluationReason.INVALID_GROUP_DEFINITION,
            condition_results=condition_results,
        )

    outcomes = {result.outcome for result in condition_results}
    if group_operator is GroupOperator.ALL_OF:
        if EvaluationOutcome.FAIL in outcomes:
            outcome = EvaluationOutcome.FAIL
            reason = GroupEvaluationReason.A_CONDITION_FAILED
        elif EvaluationOutcome.UNKNOWN in outcomes:
            outcome = EvaluationOutcome.UNKNOWN
            reason = GroupEvaluationReason.A_CONDITION_REMAINED_UNKNOWN
        else:
            outcome = EvaluationOutcome.PASS
            reason = GroupEvaluationReason.ALL_CONDITIONS_PASSED
    elif group_operator is GroupOperator.ANY_OF:
        if EvaluationOutcome.PASS in outcomes:
            outcome = EvaluationOutcome.PASS
            reason = GroupEvaluationReason.AT_LEAST_ONE_CONDITION_PASSED
        elif EvaluationOutcome.UNKNOWN in outcomes:
            outcome = EvaluationOutcome.UNKNOWN
            reason = GroupEvaluationReason.A_CONDITION_REMAINED_UNKNOWN
        else:
            outcome = EvaluationOutcome.FAIL
            reason = GroupEvaluationReason.ALL_CONDITIONS_FAILED
    else:
        return GroupEvaluationResult(
            scheme_id=scheme_id,
            group_id=group_id,
            group_operator=group_operator,
            outcome=EvaluationOutcome.UNKNOWN,
            reason_code=GroupEvaluationReason.INVALID_GROUP_OPERATOR,
            condition_results=condition_results,
        )

    return GroupEvaluationResult(
        scheme_id=scheme_id,
        group_id=group_id,
        group_operator=group_operator,
        outcome=outcome,
        reason_code=reason,
        condition_results=condition_results,
    )


def _scheme_result(
    scheme_id: str,
    outcome: EvaluationOutcome,
    reason: SchemeEvaluationReason,
    groups: Sequence[GroupEvaluationResult] = (),
) -> SchemeEvaluationResult:
    return SchemeEvaluationResult(
        scheme_id=scheme_id,
        outcome=outcome,
        reason_code=reason,
        group_results=tuple(sorted(groups, key=lambda group: group.group_id)),
    )


def evaluate_scheme(
    scheme: SchemeRecord,
    rules: Sequence[EligibilityRuleRecord],
    applicant: ApplicantFacts | dict[str, Any],
    *,
    applicable_rule_ids: Sequence[str] | None = None,
    evaluated_at: datetime | None = None,
) -> SchemeEvaluationResult:
    """Aggregate a complete scheme rule set; this is not a final eligibility decision."""
    scheme_id = scheme.scheme_id
    referenced_ids = tuple(applicable_rule_ids if applicable_rule_ids is not None else scheme.eligibility_rule_ids)
    if not referenced_ids or not rules:
        return _scheme_result(
            scheme_id,
            EvaluationOutcome.UNKNOWN,
            SchemeEvaluationReason.NO_ELIGIBILITY_RULES_DEFINED,
        )

    supplied_ids = [rule.rule_id for rule in rules]
    if (
        len(supplied_ids) != len(set(supplied_ids))
        or set(supplied_ids) != set(referenced_ids)
        or not set(referenced_ids).issubset(set(scheme.eligibility_rule_ids))
        or any(rule.scheme_id != scheme_id for rule in rules)
    ):
        return _scheme_result(
            scheme_id,
            EvaluationOutcome.UNKNOWN,
            SchemeEvaluationReason.INCOMPLETE_OR_INVALID_RULE_SET,
        )

    rules_by_group: dict[str, list[EligibilityRuleRecord]] = defaultdict(list)
    for rule in rules:
        rules_by_group[rule.group_id].append(rule)

    group_results: list[GroupEvaluationResult] = []
    for group_id in sorted(rules_by_group):
        group_rules = sorted(rules_by_group[group_id], key=lambda rule: rule.rule_id)
        # Select deterministically; evaluate_group will mark mixed operators invalid.
        group_operator = group_rules[0].group_operator
        group_results.append(
            evaluate_group(
                scheme_id,
                group_id,
                group_operator,
                group_rules,
                applicant,
                evaluated_at=evaluated_at,
            )
        )

    outcomes = {group.outcome for group in group_results}
    if EvaluationOutcome.FAIL in outcomes:
        return _scheme_result(
            scheme_id,
            EvaluationOutcome.FAIL,
            SchemeEvaluationReason.A_GROUP_FAILED,
            group_results,
        )
    if EvaluationOutcome.UNKNOWN in outcomes:
        return _scheme_result(
            scheme_id,
            EvaluationOutcome.UNKNOWN,
            SchemeEvaluationReason.A_GROUP_REMAINED_UNKNOWN,
            group_results,
        )
    return _scheme_result(
        scheme_id,
        EvaluationOutcome.PASS,
        SchemeEvaluationReason.ALL_GROUPS_PASSED,
        group_results,
    )
