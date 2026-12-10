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
    EligibilityRuleRecord,
    RuleVerificationStatus,
    SchemeRecord,
    SchemeVerificationStatus,
    SourceRecord,
    SourceVerificationStatus,
)

from .eligibility_aggregator import SchemeEvaluationResult, evaluate_scheme
from .eligibility_evaluator import EvaluationOutcome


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
) -> EligibilityGateResult:
    return EligibilityGateResult(
        scheme_id=scheme_id,
        outcome=outcome,
        gates_passed=gates_passed,
        issues=tuple(sorted(set(issues), key=_issue_sort_key)),
        rule_ids=tuple(sorted(rule_ids)),
        source_ids=tuple(sorted(source_ids)),
        scheme_result=scheme_result,
    )


def evaluate_eligibility_with_gates(
    scheme: SchemeRecord,
    rules: Sequence[EligibilityRuleRecord],
    sources: Sequence[SourceRecord],
    applicant: dict[str, Any],
    evaluation_date: date,
    evaluated_at: datetime,
    policy: EligibilityGatePolicy,
) -> EligibilityGateResult:
    """Apply explicit verification/freshness gates, then aggregate eligible rules.

    The function uses only the supplied date, timestamp, and policy. A passing
    gate does not itself establish eligibility; it permits rule aggregation
    after checks, without replacing any legal or administrative decision.
    """
    scheme_id = scheme.scheme_id
    referenced_rule_ids = set(scheme.eligibility_rule_ids)
    supplied_rule_ids = {rule.rule_id for rule in rules}
    result_rule_ids = referenced_rule_ids | supplied_rule_ids
    required_source_ids = set(scheme.source_ids)
    for rule in rules:
        required_source_ids.update(rule.source_ids)
    supplied_source_ids = {source.source_id for source in sources}
    result_source_ids = required_source_ids | supplied_source_ids

    issues: list[EligibilityGateIssue] = []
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

    supplied_rule_ids_list = [rule.rule_id for rule in rules]
    for rule_id, count in Counter(supplied_rule_ids_list).items():
        if count > 1:
            issues.append(
                EligibilityGateIssue(
                    GateRecordType.RULE,
                    rule_id,
                    EligibilityGateIssueCode.INVALID_OR_INCOMPLETE_RULE_SET,
                )
            )
    if (
        len(supplied_rule_ids_list) != len(set(supplied_rule_ids_list))
        or supplied_rule_ids != referenced_rule_ids
        or any(rule.scheme_id != scheme_id for rule in rules)
    ):
        issues.append(
            EligibilityGateIssue(
                GateRecordType.SCHEME,
                scheme_id,
                EligibilityGateIssueCode.INVALID_OR_INCOMPLETE_RULE_SET,
            )
        )
    for missing_id in referenced_rule_ids - supplied_rule_ids:
        issues.append(
            EligibilityGateIssue(
                GateRecordType.RULE,
                missing_id,
                EligibilityGateIssueCode.INVALID_OR_INCOMPLETE_RULE_SET,
            )
        )
    for extra_id in supplied_rule_ids - referenced_rule_ids:
        issues.append(
            EligibilityGateIssue(
                GateRecordType.RULE,
                extra_id,
                EligibilityGateIssueCode.INVALID_OR_INCOMPLETE_RULE_SET,
            )
        )

    for rule in rules:
        if rule.scheme_id != scheme_id:
            issues.append(
                EligibilityGateIssue(
                    GateRecordType.RULE,
                    rule.rule_id,
                    EligibilityGateIssueCode.INVALID_OR_INCOMPLETE_RULE_SET,
                )
            )
        if rule.verification_status is not RuleVerificationStatus.REVIEWED:
            issues.append(
                EligibilityGateIssue(
                    GateRecordType.RULE,
                    rule.rule_id,
                    EligibilityGateIssueCode.RULE_NOT_REVIEWED,
                )
            )
        if (
            rule.verification_status is RuleVerificationStatus.REVIEWED
            and not _has_review_metadata(rule.reviewed_at, rule.reviewed_by)
        ):
            issues.append(
                EligibilityGateIssue(
                    GateRecordType.RULE,
                    rule.rule_id,
                    EligibilityGateIssueCode.MISSING_REVIEW_METADATA,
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

    supplied_source_ids_list = [source.source_id for source in sources]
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

    for source in sources:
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

    if issues:
        return _build_result(
            scheme_id=scheme_id,
            outcome=EvaluationOutcome.UNKNOWN,
            gates_passed=False,
            issues=issues,
            rule_ids=result_rule_ids,
            source_ids=result_source_ids,
            scheme_result=None,
        )

    scheme_result = evaluate_scheme(scheme, rules, applicant)
    return _build_result(
        scheme_id=scheme_id,
        outcome=scheme_result.outcome,
        gates_passed=True,
        issues=(),
        rule_ids=result_rule_ids,
        source_ids=result_source_ids,
        scheme_result=scheme_result,
    )
