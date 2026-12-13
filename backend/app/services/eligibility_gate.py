"""Verification and freshness gates around deterministic scheme aggregation.

A passing gate means only that the supplied records satisfy the configured
review, effective-date, and source-freshness policy. It does not establish
eligibility or replace a legal/administrative decision.
"""

from __future__ import annotations

from dataclasses import dataclass
from collections import Counter
from datetime import date, datetime, timedelta
from enum import StrEnum
from typing import Any, Sequence

from app.schemas.knowledge_base import (
    CriterionDisposition,
    EligibilityRuleRecord,
    GroupOperator,
    InventoryStatus,
    PolicyClassification,
    PolicyScope,
    PolicyVertical,
    RuleVerificationStatus,
    SchemeRecord,
    SchemeVerificationStatus,
    SourceRecord,
    SourceVerificationStatus,
)
from app.schemas.applicant_facts import ApplicantFacts, FactVerificationStatus
from app.schemas.knowledge_base.policy_inventory import criteria_digest

from .eligibility_aggregator import SchemeEvaluationResult, evaluate_scheme
from .eligibility_evaluator import EvaluationOutcome, evaluate_rule


class MissingEffectiveDatePolicy(StrEnum):
    """How absent effective-date bounds are interpreted."""

    UNKNOWN = "unknown"
    UNBOUNDED = "unbounded"


@dataclass(frozen=True, slots=True)
class EligibilityGatePolicy:
    """Caller-supplied freshness duration and missing-date interpretation.

    Both values are required; this service deliberately defines no freshness
    duration or deployment-specific default.
    """

    max_source_age: timedelta
    missing_effective_date_policy: MissingEffectiveDatePolicy
    authorized_policy_reviewers: frozenset[str] = frozenset()
    require_server_attestation: bool = False


class GateRecordType(StrEnum):
    SCHEME = "scheme"
    RULE = "rule"
    SOURCE = "source"


class EligibilityGateIssueCode(StrEnum):
    SCHEME_NOT_REVIEWED = "scheme_not_reviewed"
    RULE_NOT_REVIEWED = "rule_not_reviewed"
    SOURCE_NOT_VERIFIED = "source_not_verified"
    SOURCE_UNAVAILABLE = "source_unavailable"
    SOURCE_SUPERSEDED = "source_superseded"
    SOURCE_CONFLICTING = "source_conflicting"
    MISSING_REVIEW_METADATA = "missing_review_metadata"
    INVALID_OR_INCOMPLETE_RULE_SET = "invalid_or_incomplete_rule_set"
    INVALID_GROUP_OPERATOR = "invalid_group_operator"
    INVALID_OR_INCOMPLETE_SOURCE_SET = "invalid_or_incomplete_source_set"
    SCHEME_NOT_YET_EFFECTIVE = "scheme_not_yet_effective"
    SCHEME_EXPIRED = "scheme_expired"
    RULE_NOT_YET_EFFECTIVE = "rule_not_yet_effective"
    RULE_EXPIRED = "rule_expired"
    SOURCE_NOT_YET_EFFECTIVE = "source_not_yet_effective"
    SOURCE_EXPIRED = "source_expired"
    SOURCE_LAST_CHECKED_MISSING = "source_last_checked_missing"
    SOURCE_LAST_CHECKED_IN_FUTURE = "source_last_checked_in_future"
    SOURCE_STALE = "source_stale"
    INVALID_EVALUATION_TIMESTAMP = "invalid_evaluation_timestamp"
    INVALID_EVALUATION_DATE = "invalid_evaluation_date"
    INVALID_FRESHNESS_POLICY = "invalid_freshness_policy"
    MISSING_EFFECTIVE_DATES = "missing_effective_dates_under_policy"
    INVALID_EFFECTIVE_DATE_RANGE = "invalid_effective_date_range"
    INVALID_SOURCE_LAST_CHECKED_TIMESTAMP = "invalid_source_last_checked_timestamp"
    POLICY_INVENTORY_INCOMPLETE = "policy_inventory_incomplete"
    POLICY_INVENTORY_ATTESTATION_INVALID = "policy_inventory_attestation_invalid"
    POLICY_CRITERION_UNRESOLVED = "policy_criterion_unresolved"
    POLICY_RULE_MAPPING_MISSING = "policy_rule_mapping_missing"
    POLICY_RULE_MAPPING_INVALID = "policy_rule_mapping_invalid"
    POLICY_SOURCE_REFERENCE_MISSING = "policy_source_reference_missing"
    FACT_EVIDENCE_INSUFFICIENT = "fact_evidence_insufficient"
    FACT_EVIDENCE_MISSING = "fact_evidence_missing"
    FACT_EVIDENCE_STALE = "fact_evidence_stale"
    FACT_EVIDENCE_POLICY_MISSING = "fact_evidence_policy_missing"
    FACT_EVIDENCE_INVALID = "fact_evidence_invalid"
    FACT_NOT_VERIFIED = "fact_not_verified"
    UNSUPPORTED_LEGACY_INPUT = "unsupported_legacy_input"


@dataclass(frozen=True, slots=True)
class EligibilityGateIssue:
    record_type: GateRecordType
    record_id: str
    reason_code: EligibilityGateIssueCode


@dataclass(frozen=True, slots=True)
class EligibilityGateResult:
    scheme_id: str
    outcome: EvaluationOutcome
    gates_passed: bool
    issues: tuple[EligibilityGateIssue, ...]
    rule_ids: tuple[str, ...]
    source_ids: tuple[str, ...]
    scheme_result: SchemeEvaluationResult | None
    authoritative: bool = False


def _is_aware(value: Any) -> bool:
    return (
        isinstance(value, datetime)
        and value.tzinfo is not None
        and value.utcoffset() is not None
    )


def _is_plain_date(value: Any) -> bool:
    return isinstance(value, date) and not isinstance(value, datetime)


def _has_review_metadata(reviewed_at: Any, reviewed_by: Any) -> bool:
    return _is_aware(reviewed_at) and isinstance(reviewed_by, str) and bool(reviewed_by.strip())


def _issue_sort_key(issue: EligibilityGateIssue) -> tuple[str, str, str]:
    return issue.record_type.value, issue.record_id, issue.reason_code.value


def _inventory_scope_issues(scheme: SchemeRecord, scope: PolicyScope, policy: EligibilityGatePolicy) -> list[EligibilityGateIssue]:
    inventory = scheme.policy_inventory.scheme_wide if scope is PolicyScope.SCHEME_WIDE else scheme.policy_inventory.verticals.get(PolicyVertical(scope.value))
    if inventory is None:
        return [EligibilityGateIssue(GateRecordType.SCHEME, scheme.scheme_id, EligibilityGateIssueCode.POLICY_INVENTORY_INCOMPLETE)]
    if inventory.status is not InventoryStatus.COMPLETE:
        return [EligibilityGateIssue(GateRecordType.SCHEME, scheme.scheme_id, EligibilityGateIssueCode.POLICY_INVENTORY_INCOMPLETE)]
    if not inventory.attestation_history:
        return [EligibilityGateIssue(GateRecordType.SCHEME, scheme.scheme_id, EligibilityGateIssueCode.POLICY_INVENTORY_ATTESTATION_INVALID)]
    attestation = inventory.attestation_history[-1]
    valid = (
        attestation.version == inventory.version
        and attestation.scope == scope.value
        and attestation.criteria_digest == criteria_digest(attestation.criteria_snapshot)
        and attestation.criteria_digest == criteria_digest(inventory.criteria)
        and _is_aware(attestation.attested_at)
        and attestation.attested_by in policy.authorized_policy_reviewers
    )
    if not valid:
        return [EligibilityGateIssue(GateRecordType.SCHEME, scheme.scheme_id, EligibilityGateIssueCode.POLICY_INVENTORY_ATTESTATION_INVALID)]
    return []


def _effective_date_issues(
    *,
    record_type: GateRecordType,
    record_id: str,
    effective_from: Any,
    effective_until: Any,
    evaluation_date: date | None,
    missing_date_policy: MissingEffectiveDatePolicy | None,
) -> list[EligibilityGateIssue]:
    issues: list[EligibilityGateIssue] = []
    if evaluation_date is None:
        return issues

    if (effective_from is not None and not _is_plain_date(effective_from)) or (
        effective_until is not None and not _is_plain_date(effective_until)
    ):
        return [
            EligibilityGateIssue(
                record_type,
                record_id,
                EligibilityGateIssueCode.INVALID_EFFECTIVE_DATE_RANGE,
            )
        ]

    has_missing_bound = effective_from is None or effective_until is None
    if has_missing_bound and missing_date_policy is MissingEffectiveDatePolicy.UNKNOWN:
        issues.append(
            EligibilityGateIssue(
                record_type,
                record_id,
                EligibilityGateIssueCode.MISSING_EFFECTIVE_DATES,
            )
        )

    if (
        effective_from is not None
        and effective_until is not None
        and effective_from > effective_until
    ):
        return issues + [
            EligibilityGateIssue(
                record_type,
                record_id,
                EligibilityGateIssueCode.INVALID_EFFECTIVE_DATE_RANGE,
            )
        ]

    if effective_from is not None and evaluation_date < effective_from:
        issues.append(
            EligibilityGateIssue(
                record_type,
                record_id,
                {
                    GateRecordType.SCHEME: EligibilityGateIssueCode.SCHEME_NOT_YET_EFFECTIVE,
                    GateRecordType.RULE: EligibilityGateIssueCode.RULE_NOT_YET_EFFECTIVE,
                    GateRecordType.SOURCE: EligibilityGateIssueCode.SOURCE_NOT_YET_EFFECTIVE,
                }[record_type],
            )
        )
    if effective_until is not None and evaluation_date > effective_until:
        issues.append(
            EligibilityGateIssue(
                record_type,
                record_id,
                {
                    GateRecordType.SCHEME: EligibilityGateIssueCode.SCHEME_EXPIRED,
                    GateRecordType.RULE: EligibilityGateIssueCode.RULE_EXPIRED,
                    GateRecordType.SOURCE: EligibilityGateIssueCode.SOURCE_EXPIRED,
                }[record_type],
            )
        )
    return issues


def _build_result(
    *,
    scheme_id: str,
    outcome: EvaluationOutcome,
    gates_passed: bool,
    issues: Sequence[EligibilityGateIssue],
    rule_ids: set[str],
    source_ids: set[str],
    scheme_result: SchemeEvaluationResult | None,
    authoritative: bool = False,
) -> EligibilityGateResult:
    return EligibilityGateResult(
        scheme_id=scheme_id,
        outcome=outcome,
        gates_passed=gates_passed,
        issues=tuple(sorted(set(issues), key=_issue_sort_key)),
        rule_ids=tuple(sorted(rule_ids)),
        source_ids=tuple(sorted(source_ids)),
        scheme_result=scheme_result,
        authoritative=authoritative,
    )


def evaluate_eligibility_with_gates(
    scheme: SchemeRecord,
    rules: Sequence[EligibilityRuleRecord],
    sources: Sequence[SourceRecord],
    applicant: ApplicantFacts | dict[str, Any],
    evaluation_date: date,
    evaluated_at: datetime,
    policy: EligibilityGatePolicy,
    vertical: PolicyVertical | str | None = None,
    attestation_verifier: Any | None = None,
) -> EligibilityGateResult:
    """Apply explicit verification/freshness gates, then aggregate eligible rules.

    The function uses only the supplied date, timestamp, and policy. A passing
    gate does not itself establish eligibility; it permits rule aggregation
    after checks, without replacing any legal or administrative decision.
    """
    scheme_id = scheme.scheme_id
    referenced_rule_ids = set(scheme.eligibility_rule_ids)
    valid_vertical: PolicyVertical | None
    try:
        valid_vertical = PolicyVertical(vertical) if vertical is not None else None
    except ValueError:
        valid_vertical = None
    applicable_scopes = [PolicyScope.SCHEME_WIDE]
    if valid_vertical is not None:
        applicable_scopes.append(PolicyScope(valid_vertical.value))
    required_source_ids = set(scheme.source_ids)
    selected_criteria = []
    for scope in applicable_scopes:
        scope_inventory = scheme.policy_inventory.scheme_wide if scope is PolicyScope.SCHEME_WIDE else scheme.policy_inventory.verticals.get(valid_vertical)
        if scope_inventory:
            selected_criteria.extend(scope_inventory.criteria)
            for criterion in scope_inventory.criteria:
                if criterion.classification is PolicyClassification.MANDATORY_ELIGIBILITY:
                    required_source_ids.update(criterion.source_ids)
    # Only mandatory applicant conditions participate in the eligibility
    # aggregation. Other policy classifications remain in the inventory for
    # review and later ranking/project/workflow processing.
    selected_rule_ids = {
        rule_id
        for criterion in selected_criteria
        if criterion.classification is PolicyClassification.MANDATORY_ELIGIBILITY
        and criterion.disposition is CriterionDisposition.IMPLEMENTED
        for rule_id in criterion.rule_ids
    }
    invalid_nonmandatory_mappings = [
        (criterion, rule_id)
        for criterion in selected_criteria
        if criterion.classification is not PolicyClassification.MANDATORY_ELIGIBILITY
        for rule_id in criterion.rule_ids
    ]
    invalid_nonmandatory_implementations = [
        criterion
        for criterion in selected_criteria
        if criterion.classification is not PolicyClassification.MANDATORY_ELIGIBILITY
        and criterion.disposition is CriterionDisposition.IMPLEMENTED
    ]
    all_inventory_rule_ids: set[str] = set()
    all_inventory_source_ids = set(scheme.source_ids)
    rule_mapping_locations: dict[str, list[tuple[PolicyScope, str, PolicyClassification]]] = {}
    scope_inventory_pairs = [(PolicyScope.SCHEME_WIDE, scheme.policy_inventory.scheme_wide)] + [
        (PolicyScope(vertical.value), scope_inventory)
        for vertical, scope_inventory in scheme.policy_inventory.verticals.items()
    ]
    for scope, scope_inventory in scope_inventory_pairs:
        all_inventory_rule_ids.update(rule_id for criterion in scope_inventory.criteria for rule_id in criterion.rule_ids)
        all_inventory_source_ids.update(source_id for criterion in scope_inventory.criteria for source_id in criterion.source_ids)
        for criterion in scope_inventory.criteria:
            for rule_id in criterion.rule_ids:
                rule_mapping_locations.setdefault(rule_id, []).append((scope, criterion.criterion_id, criterion.classification))
    for rule in rules:
        if rule.rule_id in all_inventory_rule_ids and rule.scheme_id == scheme_id:
            all_inventory_source_ids.update(rule.source_ids)
    rules_by_id = {rule.rule_id: rule for rule in rules}
    selected_rules = [rules_by_id[rule_id] for rule_id in sorted(selected_rule_ids) if rule_id in rules_by_id]
    selected_supplied_rule_ids = [rule.rule_id for rule in rules if rule.rule_id in selected_rule_ids]
    invalid_extra_rules = [rule for rule in rules if rule.rule_id not in referenced_rule_ids and rule.rule_id not in all_inventory_rule_ids]
    invalid_referenced_rules = [rule for rule in rules if rule.rule_id in referenced_rule_ids and (rule.scheme_id != scheme_id or rule.rule_id not in all_inventory_rule_ids)]
    result_rule_ids = (
        selected_rule_ids
        | set(selected_supplied_rule_ids)
        | {rule.rule_id for rule in invalid_extra_rules + invalid_referenced_rules}
        | {rule_id for _, rule_id in invalid_nonmandatory_mappings}
    )
    for rule in selected_rules:
        required_source_ids.update(rule.source_ids)
    # Preserve source diagnostics for malformed extra/cross-scheme records, but
    # do not let correctly inventoried rules for another vertical affect this one.
    for rule in invalid_extra_rules + invalid_referenced_rules:
        if rule.scheme_id != scheme_id or rule.rule_id not in referenced_rule_ids:
            required_source_ids.update(rule.source_ids)
    for _, rule_id in invalid_nonmandatory_mappings:
        if rule_id in rules_by_id:
            required_source_ids.update(rules_by_id[rule_id].source_ids)
    unrelated_vertical_source_ids = all_inventory_source_ids - required_source_ids
    unexpected_sources = {source.source_id for source in sources} - required_source_ids - unrelated_vertical_source_ids
    required_source_ids.update(unexpected_sources)
    relevant_sources = [source for source in sources if source.source_id in required_source_ids]
    supplied_source_ids = {source.source_id for source in relevant_sources}
    result_source_ids = required_source_ids | supplied_source_ids

    issues: list[EligibilityGateIssue] = []
    if not selected_rule_ids:
        issues.append(EligibilityGateIssue(GateRecordType.SCHEME, scheme_id, EligibilityGateIssueCode.POLICY_RULE_MAPPING_MISSING))
    if unexpected_sources:
        issues.append(EligibilityGateIssue(GateRecordType.SCHEME, scheme_id, EligibilityGateIssueCode.INVALID_OR_INCOMPLETE_SOURCE_SET))
        for source_id in sorted(unexpected_sources):
            issues.append(EligibilityGateIssue(GateRecordType.SOURCE, source_id, EligibilityGateIssueCode.INVALID_OR_INCOMPLETE_SOURCE_SET))
    if valid_vertical is None:
        issues.append(EligibilityGateIssue(GateRecordType.SCHEME, scheme_id, EligibilityGateIssueCode.POLICY_INVENTORY_INCOMPLETE))
    else:
        for scope in applicable_scopes:
            issues.extend(_inventory_scope_issues(scheme, scope, policy))
            if attestation_verifier is not None or policy.require_server_attestation:
                if attestation_verifier is None:
                    issues.append(EligibilityGateIssue(GateRecordType.SCHEME, scheme_id, EligibilityGateIssueCode.POLICY_INVENTORY_ATTESTATION_INVALID))
                else:
                    att_res = attestation_verifier.verify(scheme, scope, selected_rules, relevant_sources)
                    if not att_res.valid:
                        issues.append(EligibilityGateIssue(GateRecordType.SCHEME, scheme_id, EligibilityGateIssueCode.POLICY_INVENTORY_ATTESTATION_INVALID))
    if len(selected_supplied_rule_ids) != len(set(selected_supplied_rule_ids)):
        for rule_id, count in Counter(selected_supplied_rule_ids).items():
            if count > 1:
                issues.append(EligibilityGateIssue(GateRecordType.RULE, rule_id, EligibilityGateIssueCode.INVALID_OR_INCOMPLETE_RULE_SET))
    for rule in invalid_extra_rules:
        issues.append(EligibilityGateIssue(GateRecordType.RULE, rule.rule_id, EligibilityGateIssueCode.INVALID_OR_INCOMPLETE_RULE_SET))
    if invalid_extra_rules or invalid_referenced_rules or (referenced_rule_ids - all_inventory_rule_ids):
        issues.append(EligibilityGateIssue(GateRecordType.SCHEME, scheme_id, EligibilityGateIssueCode.INVALID_OR_INCOMPLETE_RULE_SET))
    if len({criterion.criterion_id for criterion in selected_criteria}) != len(selected_criteria):
        issues.append(EligibilityGateIssue(GateRecordType.SCHEME, scheme_id, EligibilityGateIssueCode.POLICY_RULE_MAPPING_INVALID))
    for criterion, rule_id in invalid_nonmandatory_mappings:
        issues.append(EligibilityGateIssue(GateRecordType.SCHEME, criterion.criterion_id, EligibilityGateIssueCode.POLICY_RULE_MAPPING_INVALID))
        issues.append(EligibilityGateIssue(GateRecordType.RULE, rule_id, EligibilityGateIssueCode.POLICY_RULE_MAPPING_INVALID))
        issues.append(EligibilityGateIssue(GateRecordType.SCHEME, scheme_id, EligibilityGateIssueCode.INVALID_OR_INCOMPLETE_RULE_SET))
    for criterion in invalid_nonmandatory_implementations:
        issues.append(EligibilityGateIssue(GateRecordType.SCHEME, criterion.criterion_id, EligibilityGateIssueCode.POLICY_RULE_MAPPING_INVALID))
        issues.append(EligibilityGateIssue(GateRecordType.SCHEME, scheme_id, EligibilityGateIssueCode.INVALID_OR_INCOMPLETE_RULE_SET))
    for rule_id, locations in rule_mapping_locations.items():
        if len(locations) > 1 and (rule_id in selected_rule_ids or rule_id in referenced_rule_ids):
            issues.append(EligibilityGateIssue(GateRecordType.RULE, rule_id, EligibilityGateIssueCode.POLICY_RULE_MAPPING_INVALID))
            issues.append(EligibilityGateIssue(GateRecordType.SCHEME, scheme_id, EligibilityGateIssueCode.POLICY_RULE_MAPPING_INVALID))
    for missing_mapping_id in referenced_rule_ids - all_inventory_rule_ids:
        issues.append(EligibilityGateIssue(GateRecordType.RULE, missing_mapping_id, EligibilityGateIssueCode.POLICY_RULE_MAPPING_MISSING))
    for rule in invalid_referenced_rules:
        issues.append(EligibilityGateIssue(GateRecordType.RULE, rule.rule_id, EligibilityGateIssueCode.INVALID_OR_INCOMPLETE_RULE_SET))
    selected_group_locations: dict[str, set[tuple[PolicyScope, str]]] = {}
    selected_group_rule_ids: dict[str, list[str]] = {}
    selected_group_operators: dict[str, set[Any]] = {}
    for rule in selected_rules:
        if not (isinstance(rule.group_operator, GroupOperator) and rule.group_operator in (GroupOperator.ALL_OF, GroupOperator.ANY_OF)):
            issues.append(EligibilityGateIssue(GateRecordType.RULE, rule.rule_id, EligibilityGateIssueCode.INVALID_GROUP_OPERATOR))
        selected_group_locations.setdefault(rule.group_id, set()).add((rule.policy_scope, rule.criterion_id))
        selected_group_rule_ids.setdefault(rule.group_id, []).append(rule.rule_id)
        selected_group_operators.setdefault(rule.group_id, set()).add(rule.group_operator)
    for group_id, operators in selected_group_operators.items():
        if len(operators) > 1:
            for rule_id in selected_group_rule_ids[group_id]:
                issues.append(EligibilityGateIssue(GateRecordType.RULE, rule_id, EligibilityGateIssueCode.INVALID_GROUP_OPERATOR))
    for group_id, locations in selected_group_locations.items():
        if len(locations) > 1:
            for rule_id in selected_group_rule_ids[group_id]:
                issues.append(EligibilityGateIssue(GateRecordType.RULE, rule_id, EligibilityGateIssueCode.POLICY_RULE_MAPPING_INVALID))
            issues.append(EligibilityGateIssue(GateRecordType.SCHEME, scheme_id, EligibilityGateIssueCode.POLICY_RULE_MAPPING_INVALID))
    for criterion in selected_criteria:
        if criterion.classification is PolicyClassification.MANDATORY_ELIGIBILITY and not criterion.source_ids:
            issues.append(EligibilityGateIssue(GateRecordType.SCHEME, criterion.criterion_id, EligibilityGateIssueCode.POLICY_SOURCE_REFERENCE_MISSING))
        if not _has_review_metadata(criterion.reviewed_at, criterion.reviewed_by) or criterion.reviewed_by not in policy.authorized_policy_reviewers:
            issues.append(EligibilityGateIssue(GateRecordType.SCHEME, criterion.criterion_id, EligibilityGateIssueCode.POLICY_INVENTORY_ATTESTATION_INVALID))
        if criterion.classification.value == "mandatory_eligibility" and criterion.disposition is CriterionDisposition.UNRESOLVED:
            issues.append(EligibilityGateIssue(GateRecordType.SCHEME, criterion.criterion_id, EligibilityGateIssueCode.POLICY_CRITERION_UNRESOLVED))
        if criterion.classification.value == "mandatory_eligibility" and criterion.disposition is CriterionDisposition.IMPLEMENTED and not criterion.rule_ids:
            issues.append(EligibilityGateIssue(GateRecordType.SCHEME, criterion.criterion_id, EligibilityGateIssueCode.POLICY_RULE_MAPPING_MISSING))
        if criterion.disposition is CriterionDisposition.NOT_APPLICABLE:
            if (not criterion.reviewed_by or criterion.reviewed_by not in policy.authorized_policy_reviewers or not _has_review_metadata(criterion.reviewed_at, criterion.reviewed_by)):
                issues.append(EligibilityGateIssue(GateRecordType.SCHEME, criterion.criterion_id, EligibilityGateIssueCode.POLICY_INVENTORY_ATTESTATION_INVALID))
    if selected_rule_ids != {rule_id for criterion in selected_criteria for rule_id in criterion.rule_ids}:
        issues.append(EligibilityGateIssue(GateRecordType.SCHEME, scheme_id, EligibilityGateIssueCode.POLICY_RULE_MAPPING_MISSING))
    for rule_id in selected_rule_ids:
        rule = rules_by_id.get(rule_id)
        if rule is None or rule_id not in referenced_rule_ids:
            issues.append(EligibilityGateIssue(GateRecordType.RULE, rule_id, EligibilityGateIssueCode.POLICY_RULE_MAPPING_MISSING))
            issues.append(EligibilityGateIssue(GateRecordType.SCHEME, scheme_id, EligibilityGateIssueCode.INVALID_OR_INCOMPLETE_RULE_SET))
            continue
        mapped_with_scope = []
        for scope in applicable_scopes:
            scope_inventory = scheme.policy_inventory.scheme_wide if scope is PolicyScope.SCHEME_WIDE else scheme.policy_inventory.verticals.get(valid_vertical)
            if scope_inventory:
                mapped_with_scope.extend((scope, criterion) for criterion in scope_inventory.criteria if rule_id in criterion.rule_ids)
        if len(mapped_with_scope) != 1 or rule.criterion_id != mapped_with_scope[0][1].criterion_id or rule.policy_scope is not mapped_with_scope[0][0]:
            issues.append(EligibilityGateIssue(GateRecordType.RULE, rule_id, EligibilityGateIssueCode.POLICY_RULE_MAPPING_INVALID))
    for criterion in selected_criteria:
        if (
            criterion.classification is PolicyClassification.MANDATORY_ELIGIBILITY
            and criterion.disposition is CriterionDisposition.IMPLEMENTED
            and not criterion.rule_ids
        ):
            issues.append(EligibilityGateIssue(GateRecordType.SCHEME, criterion.criterion_id, EligibilityGateIssueCode.POLICY_RULE_MAPPING_MISSING))
    valid_evaluation_date = _is_plain_date(evaluation_date)
    valid_evaluated_at = _is_aware(evaluated_at)
    if not valid_evaluation_date:
        issues.append(
            EligibilityGateIssue(
                GateRecordType.SCHEME,
                scheme_id,
                EligibilityGateIssueCode.INVALID_EVALUATION_DATE,
            )
        )
    if not valid_evaluated_at:
        issues.append(
            EligibilityGateIssue(
                GateRecordType.SCHEME,
                scheme_id,
                EligibilityGateIssueCode.INVALID_EVALUATION_TIMESTAMP,
            )
        )

    valid_max_age = isinstance(policy, EligibilityGatePolicy) and isinstance(
        policy.max_source_age, timedelta
    ) and policy.max_source_age > timedelta(0)
    valid_missing_date_policy = isinstance(policy, EligibilityGatePolicy) and isinstance(
        policy.missing_effective_date_policy, MissingEffectiveDatePolicy
    )
    if not valid_max_age or not valid_missing_date_policy:
        issues.append(
            EligibilityGateIssue(
                GateRecordType.SCHEME,
                scheme_id,
                EligibilityGateIssueCode.INVALID_FRESHNESS_POLICY,
            )
        )
    max_source_age = policy.max_source_age if valid_max_age else None
    missing_date_policy = (
        policy.missing_effective_date_policy if valid_missing_date_policy else None
    )
    # An invalid missing-date policy fails closed, just like the `unknown` option.
    effective_policy = (
        missing_date_policy
        if missing_date_policy is not None
        else MissingEffectiveDatePolicy.UNKNOWN
    )

    if scheme.verification_status is not SchemeVerificationStatus.REVIEWED:
        issues.append(
            EligibilityGateIssue(
                GateRecordType.SCHEME,
                scheme_id,
                EligibilityGateIssueCode.SCHEME_NOT_REVIEWED,
            )
        )
    if (
        scheme.verification_status is SchemeVerificationStatus.REVIEWED
        and not _has_review_metadata(scheme.last_verified_at, scheme.reviewed_by)
    ):
        issues.append(
            EligibilityGateIssue(
                GateRecordType.SCHEME,
                scheme_id,
                EligibilityGateIssueCode.MISSING_REVIEW_METADATA,
            )
        )
    issues.extend(
        _effective_date_issues(
            record_type=GateRecordType.SCHEME,
            record_id=scheme_id,
            effective_from=scheme.validity.effective_from,
            effective_until=scheme.validity.effective_until,
            evaluation_date=evaluation_date if valid_evaluation_date else None,
            missing_date_policy=effective_policy,
        )
    )

    for missing_id in selected_rule_ids - set(selected_supplied_rule_ids):
        issues.append(
            EligibilityGateIssue(
                GateRecordType.RULE,
                missing_id,
                EligibilityGateIssueCode.INVALID_OR_INCOMPLETE_RULE_SET,
            )
        )
    for rule in selected_rules:
        if rule.scheme_id != scheme_id:
            issues.append(
                EligibilityGateIssue(
                    GateRecordType.RULE,
                    rule.rule_id,
                    EligibilityGateIssueCode.INVALID_OR_INCOMPLETE_RULE_SET,
                )
            )
    for rule in selected_rules:
        if rule.verification_status is not RuleVerificationStatus.REVIEWED:
            issues.append(
                EligibilityGateIssue(
                    GateRecordType.RULE,
                    rule.rule_id,
                    EligibilityGateIssueCode.RULE_NOT_REVIEWED,
                )
            )
        if rule.verification_status is RuleVerificationStatus.REVIEWED and (
            not _has_review_metadata(rule.reviewed_at, rule.reviewed_by)
            or rule.reviewed_by not in policy.authorized_policy_reviewers
        ):
            review_issue = (
                EligibilityGateIssueCode.RULE_NOT_REVIEWED
                if _has_review_metadata(rule.reviewed_at, rule.reviewed_by)
                and rule.reviewed_by not in policy.authorized_policy_reviewers
                else EligibilityGateIssueCode.MISSING_REVIEW_METADATA
            )
            issues.append(
                EligibilityGateIssue(
                    GateRecordType.RULE,
                    rule.rule_id,
                    review_issue,
                )
            )
        issues.extend(
            _effective_date_issues(
                record_type=GateRecordType.RULE,
                record_id=rule.rule_id,
                effective_from=rule.effective_from,
                effective_until=rule.effective_until,
                evaluation_date=evaluation_date if valid_evaluation_date else None,
                missing_date_policy=effective_policy,
            )
        )

    supplied_source_ids_list = [source.source_id for source in relevant_sources]
    for source_id, count in Counter(supplied_source_ids_list).items():
        if count > 1:
            issues.append(
                EligibilityGateIssue(
                    GateRecordType.SOURCE,
                    source_id,
                    EligibilityGateIssueCode.INVALID_OR_INCOMPLETE_SOURCE_SET,
                )
            )
    if (
        len(supplied_source_ids_list) != len(set(supplied_source_ids_list))
        or supplied_source_ids != required_source_ids
    ):
        issues.append(
            EligibilityGateIssue(
                GateRecordType.SCHEME,
                scheme_id,
                EligibilityGateIssueCode.INVALID_OR_INCOMPLETE_SOURCE_SET,
            )
        )
    for missing_id in required_source_ids - supplied_source_ids:
        issues.append(
            EligibilityGateIssue(
                GateRecordType.SOURCE,
                missing_id,
                EligibilityGateIssueCode.INVALID_OR_INCOMPLETE_SOURCE_SET,
            )
        )
    for extra_id in supplied_source_ids - required_source_ids:
        issues.append(
            EligibilityGateIssue(
                GateRecordType.SOURCE,
                extra_id,
                EligibilityGateIssueCode.INVALID_OR_INCOMPLETE_SOURCE_SET,
            )
        )

    for source in relevant_sources:
        if source.verification_status is SourceVerificationStatus.UNAVAILABLE:
            status_issue = EligibilityGateIssueCode.SOURCE_UNAVAILABLE
        elif source.verification_status is SourceVerificationStatus.SUPERSEDED:
            status_issue = EligibilityGateIssueCode.SOURCE_SUPERSEDED
        elif source.verification_status is SourceVerificationStatus.CONFLICTING:
            status_issue = EligibilityGateIssueCode.SOURCE_CONFLICTING
        elif source.verification_status is not SourceVerificationStatus.VERIFIED:
            status_issue = EligibilityGateIssueCode.SOURCE_NOT_VERIFIED
        else:
            status_issue = None
        if status_issue is not None:
            issues.append(
                EligibilityGateIssue(GateRecordType.SOURCE, source.source_id, status_issue)
            )
        if (
            source.verification_status is SourceVerificationStatus.VERIFIED
            and not _has_review_metadata(source.reviewed_at, source.reviewed_by)
        ):
            issues.append(
                EligibilityGateIssue(
                    GateRecordType.SOURCE,
                    source.source_id,
                    EligibilityGateIssueCode.MISSING_REVIEW_METADATA,
                )
            )
        issues.extend(
            _effective_date_issues(
                record_type=GateRecordType.SOURCE,
                record_id=source.source_id,
                effective_from=source.effective_from,
                effective_until=source.effective_until,
                evaluation_date=evaluation_date if valid_evaluation_date else None,
                missing_date_policy=effective_policy,
            )
        )

        checked_at = source.last_checked_at
        if checked_at is None:
            issues.append(
                EligibilityGateIssue(
                    GateRecordType.SOURCE,
                    source.source_id,
                    EligibilityGateIssueCode.SOURCE_LAST_CHECKED_MISSING,
                )
            )
        elif not _is_aware(checked_at):
            issues.append(
                EligibilityGateIssue(
                    GateRecordType.SOURCE,
                    source.source_id,
                    EligibilityGateIssueCode.INVALID_SOURCE_LAST_CHECKED_TIMESTAMP,
                )
            )
        elif valid_evaluated_at:
            if checked_at > evaluated_at:
                issues.append(
                    EligibilityGateIssue(
                        GateRecordType.SOURCE,
                        source.source_id,
                        EligibilityGateIssueCode.SOURCE_LAST_CHECKED_IN_FUTURE,
                    )
                )
            elif max_source_age is not None and evaluated_at - checked_at > max_source_age:
                issues.append(
                    EligibilityGateIssue(
                        GateRecordType.SOURCE,
                        source.source_id,
                        EligibilityGateIssueCode.SOURCE_STALE,
                    )
                )

    # Collect applicant evidence issues even when another independent gate fails.
    for rule in selected_rules:
        evaluated = evaluate_rule(rule, applicant, evaluated_at=evaluated_at)
        evidence_codes = {
            "fact_evidence_insufficient": EligibilityGateIssueCode.FACT_EVIDENCE_INSUFFICIENT,
            "fact_evidence_missing": EligibilityGateIssueCode.FACT_EVIDENCE_MISSING,
            "fact_evidence_stale": EligibilityGateIssueCode.FACT_EVIDENCE_STALE,
            "fact_evidence_policy_missing": EligibilityGateIssueCode.FACT_EVIDENCE_POLICY_MISSING,
            "applicant_field_missing": EligibilityGateIssueCode.FACT_EVIDENCE_MISSING,
            "applicant_value_null": EligibilityGateIssueCode.FACT_EVIDENCE_MISSING,
            "applicant_value_type_mismatch": EligibilityGateIssueCode.FACT_EVIDENCE_INVALID,
        }
        if evaluated.reason_code.value in evidence_codes:
            issue_code = evidence_codes[evaluated.reason_code.value]
            if evaluated.reason_code.value == "fact_evidence_insufficient" and isinstance(applicant, ApplicantFacts):
                fact = applicant.facts.get(rule.field.removeprefix("applicant."))
                if fact is not None and fact.verification_status is FactVerificationStatus.UNVERIFIED:
                    issue_code = EligibilityGateIssueCode.FACT_NOT_VERIFIED
            issues.append(EligibilityGateIssue(GateRecordType.RULE, rule.rule_id, issue_code))
    if issues:
        return _build_result(scheme_id=scheme_id, outcome=EvaluationOutcome.UNKNOWN, gates_passed=False, issues=issues, rule_ids=result_rule_ids, source_ids=result_source_ids, scheme_result=None)
    facts = applicant
    scheme_result = evaluate_scheme(scheme, selected_rules, facts, applicable_rule_ids=sorted(selected_rule_ids), evaluated_at=evaluated_at)
    return _build_result(
        scheme_id=scheme_id,
        outcome=scheme_result.outcome,
        gates_passed=True,
        issues=(),
        rule_ids=result_rule_ids,
        source_ids=result_source_ids,
        scheme_result=scheme_result,
        authoritative=True,
    )
