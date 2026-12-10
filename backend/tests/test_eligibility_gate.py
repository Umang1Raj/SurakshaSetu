"""Verification and freshness gate tests using synthetic contract fixtures."""

import copy
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from app.schemas.knowledge_base import (
    EligibilityRuleRecord,
    RuleVerificationStatus,
    SchemeRecord,
    SchemeValidity,
    SchemeVerificationStatus,
    SourceRecord,
    SourceVerificationStatus,
)
from app.services import eligibility_gate as gate_module
from app.services.eligibility_aggregator import (
    SchemeEvaluationReason,
    SchemeEvaluationResult,
)
from app.services.eligibility_evaluator import EvaluationOutcome
from app.services.eligibility_gate import (
    EligibilityGateIssueCode,
    EligibilityGatePolicy,
    GateRecordType,
    MissingEffectiveDatePolicy,
    evaluate_eligibility_with_gates,
)

ROOT = Path(__file__).resolve().parents[2]
SYNTHETIC = ROOT / "knowledge-base" / "examples" / "synthetic"
SCHEME_FIXTURE = SYNTHETIC / "schemes" / "SCH-KA-0001.json"
RULE_FIXTURE = SYNTHETIC / "eligibility-rules" / "RULE-KA-0001.json"
SOURCE_FIXTURE = SYNTHETIC / "sources" / "SRC-KA-0001.json"
EVALUATION_DATE = date(2026, 6, 15)
EVALUATED_AT = datetime(2026, 6, 15, 12, tzinfo=timezone.utc)
POLICY = EligibilityGatePolicy(
    max_source_age=timedelta(days=30),
    missing_effective_date_policy=MissingEffectiveDatePolicy.UNBOUNDED,
)


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def make_scheme(
    *,
    rule_ids: list[str] | None = None,
    source_ids: list[str] | None = None,
    verification_status: str = "reviewed",
    effective_from: str | None = "2026-01-01",
    effective_until: str | None = "2026-12-31",
) -> SchemeRecord:
    record = _json(SCHEME_FIXTURE)
    record.update(
        eligibility_rule_ids=rule_ids if rule_ids is not None else ["RULE-KA-0001"],
        source_ids=source_ids if source_ids is not None else ["SRC-KA-0001"],
        verification_status=verification_status,
        last_verified_at="2026-06-01T10:00:00+00:00",
        reviewed_by="synthetic-reviewer",
        validity={
            "effective_from": effective_from,
            "effective_until": effective_until,
            # This date has separate application-deadline semantics and is not expiry.
            "last_application_date": "2026-01-01",
        },
    )
    return SchemeRecord.model_validate(record)


def make_rule(
    *,
    rule_id: str = "RULE-KA-0001",
    scheme_id: str = "SCH-KA-0001",
    source_ids: list[str] | None = None,
    verification_status: str = "reviewed",
    effective_from: str | None = "2026-01-01",
    effective_until: str | None = "2026-12-31",
) -> EligibilityRuleRecord:
    record = _json(RULE_FIXTURE)
    record.update(
        rule_id=rule_id,
        scheme_id=scheme_id,
        source_ids=source_ids if source_ids is not None else ["SRC-KA-0001"],
        verification_status=verification_status,
        reviewed_at="2026-06-01T10:00:00+00:00",
        reviewed_by="synthetic-reviewer",
        effective_from=effective_from,
        effective_until=effective_until,
    )
    return EligibilityRuleRecord.model_validate(record)


def make_source(
    *,
    source_id: str = "SRC-KA-0001",
    verification_status: str = "verified",
    effective_from: str | None = "2026-01-01",
    effective_until: str | None = "2026-12-31",
    last_checked_at: str | None = "2026-06-15T12:00:00+00:00",
    retrieved_at: str = "2026-06-15T11:00:00+00:00",
) -> SourceRecord:
    record = _json(SOURCE_FIXTURE)
    record.update(
        source_id=source_id,
        verification_status=verification_status,
        reviewed_at="2026-06-01T10:00:00+00:00",
        reviewed_by="synthetic-reviewer",
        effective_from=effective_from,
        effective_until=effective_until,
        last_checked_at=last_checked_at,
        retrieved_at=retrieved_at,
    )
    return SourceRecord.model_validate(record)


def valid_bundle():
    return make_scheme(), [make_rule()], [make_source()]


def evaluate(
    scheme: SchemeRecord | None = None,
    rules: list[EligibilityRuleRecord] | None = None,
    sources: list[SourceRecord] | None = None,
    applicant: Any | None = None,
    evaluation_date: Any = EVALUATION_DATE,
    evaluated_at: Any = EVALUATED_AT,
    policy: Any = POLICY,
):
    default_scheme, default_rules, default_sources = valid_bundle()
    return evaluate_eligibility_with_gates(
        scheme if scheme is not None else default_scheme,
        rules if rules is not None else default_rules,
        sources if sources is not None else default_sources,
        applicant if applicant is not None else {"age_years": 25},
        evaluation_date,
        evaluated_at,
        policy,
    )


def has_issue(result, code: EligibilityGateIssueCode, record_id: str | None = None) -> bool:
    return any(
        issue.reason_code is code and (record_id is None or issue.record_id == record_id)
        for issue in result.issues
    )


@pytest.mark.parametrize(
    "status",
    ["unverified", "in_review", "needs_update", "conflicting"],
)
def test_non_reviewed_scheme_status_blocks_aggregation(status: str, monkeypatch) -> None:
    scheme, rules, sources = valid_bundle()
    scheme = scheme.model_copy(update={"verification_status": SchemeVerificationStatus(status)})
    monkeypatch.setattr(gate_module, "evaluate_scheme", lambda *args: pytest.fail("aggregator called"))

    result = evaluate(scheme, rules, sources)
    assert result.outcome is EvaluationOutcome.UNKNOWN
    assert result.gates_passed is False
    assert has_issue(result, EligibilityGateIssueCode.SCHEME_NOT_REVIEWED, scheme.scheme_id)
    assert result.scheme_result is None


def test_reviewed_scheme_with_missing_review_metadata_blocks() -> None:
    scheme, rules, sources = valid_bundle()
    malformed = scheme.model_copy(update={"last_verified_at": None, "reviewed_by": " "})
    result = evaluate(malformed, rules, sources)
    assert result.outcome is EvaluationOutcome.UNKNOWN
    assert has_issue(result, EligibilityGateIssueCode.MISSING_REVIEW_METADATA, scheme.scheme_id)


def test_reviewed_scheme_with_naive_review_timestamp_blocks() -> None:
    scheme, rules, sources = valid_bundle()
    malformed = scheme.model_copy(update={"last_verified_at": datetime(2026, 6, 1, 10)})
    result = evaluate(malformed, rules, sources)
    assert has_issue(result, EligibilityGateIssueCode.MISSING_REVIEW_METADATA, scheme.scheme_id)


@pytest.mark.parametrize("status", ["unverified", "in_review", "needs_update", "conflicting"])
def test_non_reviewed_rule_status_blocks(status: str, monkeypatch) -> None:
    scheme, rules, sources = valid_bundle()
    rules[0] = rules[0].model_copy(update={"verification_status": RuleVerificationStatus(status)})
    monkeypatch.setattr(gate_module, "evaluate_scheme", lambda *args: pytest.fail("aggregator called"))
    result = evaluate(scheme, rules, sources)
    assert result.outcome is EvaluationOutcome.UNKNOWN
    assert has_issue(result, EligibilityGateIssueCode.RULE_NOT_REVIEWED, rules[0].rule_id)


def test_reviewed_rule_with_missing_review_metadata_blocks() -> None:
    scheme, rules, sources = valid_bundle()
    rules[0] = rules[0].model_copy(update={"reviewed_at": None, "reviewed_by": None})
    result = evaluate(scheme, rules, sources)
    assert has_issue(result, EligibilityGateIssueCode.MISSING_REVIEW_METADATA, rules[0].rule_id)


@pytest.mark.parametrize(
    ("rule_ids", "rules"),
    [
        (["RULE-KA-0001", "RULE-KA-0002"], [make_rule()]),
        (["RULE-KA-0001"], [make_rule(), make_rule()]),
        (["RULE-KA-0001"], [make_rule(rule_id="RULE-KA-0002")]),
        (["RULE-KA-0001"], [make_rule(scheme_id="SCH-KA-0002")]),
    ],
    ids=["missing", "duplicate", "extra", "cross_scheme"],
)
def test_invalid_rule_sets_block_aggregation(rule_ids, rules, monkeypatch) -> None:
    scheme, _, sources = valid_bundle()
    scheme = scheme.model_copy(update={"eligibility_rule_ids": rule_ids})
    monkeypatch.setattr(gate_module, "evaluate_scheme", lambda *args: pytest.fail("aggregator called"))
    result = evaluate(scheme, rules, sources)
    assert result.outcome is EvaluationOutcome.UNKNOWN
    assert has_issue(result, EligibilityGateIssueCode.INVALID_OR_INCOMPLETE_RULE_SET)


@pytest.mark.parametrize(
    ("extra_rule", "expected_rule_issue_id"),
    [
        (
            make_rule(rule_id="RULE-KA-0002", source_ids=["SRC-KA-MISSING"]),
            "RULE-KA-0002",
        ),
        (
            make_rule(
                rule_id="RULE-KA-0002",
                scheme_id="SCH-KA-0002",
                source_ids=["SRC-KA-MISSING"],
            ),
            "RULE-KA-0002",
        ),
    ],
    ids=["extra-rule", "cross-scheme-rule"],
)
def test_every_supplied_rule_source_is_required_even_for_invalid_rules(
    extra_rule: EligibilityRuleRecord,
    expected_rule_issue_id: str,
    monkeypatch,
) -> None:
    scheme, rules, sources = valid_bundle()
    rules.append(extra_rule)
    monkeypatch.setattr(
        gate_module,
        "evaluate_scheme",
        lambda *args: pytest.fail("aggregator called"),
    )

    result = evaluate(scheme, rules, sources)

    assert result.outcome is EvaluationOutcome.UNKNOWN
    assert result.gates_passed is False
    assert has_issue(
        result,
        EligibilityGateIssueCode.INVALID_OR_INCOMPLETE_RULE_SET,
        expected_rule_issue_id,
    )
    assert has_issue(
        result,
        EligibilityGateIssueCode.INVALID_OR_INCOMPLETE_SOURCE_SET,
        "SRC-KA-MISSING",
    )
    assert "SRC-KA-MISSING" in result.source_ids


def test_multiple_gate_failures_report_exact_sorted_issue_set():
    scheme, rules, sources = valid_bundle()
    extra_rule = make_rule(
        rule_id="RULE-KA-0002",
        source_ids=["SRC-KA-MISSING"],
        verification_status="in_review",
    )
    rules.append(extra_rule)

    result = evaluate(scheme, rules, sources)

    assert result.outcome is EvaluationOutcome.UNKNOWN
    assert result.gates_passed is False
    assert [
        (issue.record_type, issue.record_id, issue.reason_code)
        for issue in result.issues
    ] == [
        (
            GateRecordType.RULE,
            "RULE-KA-0002",
            EligibilityGateIssueCode.INVALID_OR_INCOMPLETE_RULE_SET,
        ),
        (
            GateRecordType.RULE,
            "RULE-KA-0002",
            EligibilityGateIssueCode.RULE_NOT_REVIEWED,
        ),
        (
            GateRecordType.SCHEME,
            scheme.scheme_id,
            EligibilityGateIssueCode.INVALID_OR_INCOMPLETE_RULE_SET,
        ),
        (
            GateRecordType.SCHEME,
            scheme.scheme_id,
            EligibilityGateIssueCode.INVALID_OR_INCOMPLETE_SOURCE_SET,
        ),
        (
            GateRecordType.SOURCE,
            "SRC-KA-MISSING",
            EligibilityGateIssueCode.INVALID_OR_INCOMPLETE_SOURCE_SET,
        ),
    ]
    assert "SRC-KA-MISSING" in result.source_ids


@pytest.mark.parametrize(
    ("effective_from", "effective_until", "expected_code"),
    [
        ("2026-06-16", "2026-12-31", EligibilityGateIssueCode.RULE_NOT_YET_EFFECTIVE),
        ("2026-06-15", "2026-12-31", None),
        ("2026-01-01", "2026-06-15", None),
        ("2026-01-01", "2026-06-14", EligibilityGateIssueCode.RULE_EXPIRED),
    ],
    ids=["before-window", "inclusive-start", "inclusive-end", "after-window"],
)
def test_rule_effective_date_boundaries(effective_from, effective_until, expected_code) -> None:
    scheme, _, sources = valid_bundle()
    rules = [make_rule(effective_from=effective_from, effective_until=effective_until)]
    result = evaluate(scheme, rules, sources)
    if expected_code is None:
        assert result.gates_passed is True
    else:
        assert has_issue(result, expected_code, rules[0].rule_id)


@pytest.mark.parametrize(
    ("status", "expected_code"),
    [
        ("unverified", EligibilityGateIssueCode.SOURCE_NOT_VERIFIED),
        ("in_review", EligibilityGateIssueCode.SOURCE_NOT_VERIFIED),
        ("unavailable", EligibilityGateIssueCode.SOURCE_UNAVAILABLE),
        ("superseded", EligibilityGateIssueCode.SOURCE_SUPERSEDED),
        ("conflicting", EligibilityGateIssueCode.SOURCE_CONFLICTING),
    ],
)
def test_source_statuses_block_authoritative_aggregation(status, expected_code, monkeypatch) -> None:
    scheme, rules, sources = valid_bundle()
    sources[0] = sources[0].model_copy(update={"verification_status": SourceVerificationStatus(status)})
    monkeypatch.setattr(gate_module, "evaluate_scheme", lambda *args: pytest.fail("aggregator called"))
    result = evaluate(scheme, rules, sources)
    assert result.outcome is EvaluationOutcome.UNKNOWN
    assert has_issue(result, expected_code, sources[0].source_id)


def test_verified_source_with_missing_review_metadata_blocks() -> None:
    scheme, rules, sources = valid_bundle()
    sources[0] = sources[0].model_copy(update={"reviewed_at": None, "reviewed_by": ""})
    result = evaluate(scheme, rules, sources)
    assert has_issue(result, EligibilityGateIssueCode.MISSING_REVIEW_METADATA, sources[0].source_id)


@pytest.mark.parametrize(
    ("sources", "expected_code"),
    [
        ([], EligibilityGateIssueCode.INVALID_OR_INCOMPLETE_SOURCE_SET),
        ([make_source(), make_source()], EligibilityGateIssueCode.INVALID_OR_INCOMPLETE_SOURCE_SET),
        ([make_source(), make_source(source_id="SRC-KA-EXTRA")], EligibilityGateIssueCode.INVALID_OR_INCOMPLETE_SOURCE_SET),
    ],
    ids=["missing", "duplicate", "unexpected-extra"],
)
def test_invalid_source_sets_block(sources, expected_code) -> None:
    scheme, rules, _ = valid_bundle()
    result = evaluate(scheme, rules, sources)
    assert result.outcome is EvaluationOutcome.UNKNOWN
    assert has_issue(result, expected_code)


def test_duplicate_rule_and_source_ids_are_attributed_to_the_records():
    scheme, rules, sources = valid_bundle()
    result = evaluate(scheme, [rules[0], rules[0]], [sources[0], sources[0]])
    assert any(
        issue.record_type is GateRecordType.RULE
        and issue.record_id == rules[0].rule_id
        and issue.reason_code is EligibilityGateIssueCode.INVALID_OR_INCOMPLETE_RULE_SET
        for issue in result.issues
    )
    assert any(
        issue.record_type is GateRecordType.SOURCE
        and issue.record_id == sources[0].source_id
        and issue.reason_code is EligibilityGateIssueCode.INVALID_OR_INCOMPLETE_SOURCE_SET
        for issue in result.issues
    )


def test_missing_last_checked_is_not_replaced_by_retrieved_at() -> None:
    scheme, rules, sources = valid_bundle()
    sources[0] = make_source(last_checked_at=None, retrieved_at="2026-06-15T11:59:59+00:00")
    result = evaluate(scheme, rules, sources)
    assert has_issue(result, EligibilityGateIssueCode.SOURCE_LAST_CHECKED_MISSING, sources[0].source_id)


def test_future_last_checked_blocks() -> None:
    scheme, rules, sources = valid_bundle()
    sources[0] = make_source(last_checked_at="2026-06-15T12:00:01+00:00")
    result = evaluate(scheme, rules, sources)
    assert has_issue(result, EligibilityGateIssueCode.SOURCE_LAST_CHECKED_IN_FUTURE, sources[0].source_id)


@pytest.mark.parametrize(
    ("last_checked_at", "expected_code"),
    [
        ("2026-05-16T12:00:00+00:00", None),
        ("2026-05-16T11:59:59+00:00", EligibilityGateIssueCode.SOURCE_STALE),
    ],
    ids=["exact-max-age-is-fresh", "just-older-is-stale"],
)
def test_maximum_source_age_is_inclusive(last_checked_at, expected_code) -> None:
    scheme, rules, sources = valid_bundle()
    sources[0] = make_source(last_checked_at=last_checked_at)
    result = evaluate(scheme, rules, sources)
    assert (expected_code is None) is result.gates_passed
    if expected_code:
        assert has_issue(result, expected_code, sources[0].source_id)


def test_scheme_and_source_effective_date_boundaries():
    scheme, rules, sources = valid_bundle()
    cases = [
        ("2026-06-16", "2026-12-31", EligibilityGateIssueCode.SCHEME_NOT_YET_EFFECTIVE),
        ("2026-06-15", "2026-12-31", None),
        ("2026-01-01", "2026-06-15", None),
        ("2026-01-01", "2026-06-14", EligibilityGateIssueCode.SCHEME_EXPIRED),
    ]
    for effective_from, effective_until, expected_code in cases:
        updated = scheme.model_copy(
            update={
                "validity": SchemeValidity(
                    effective_from=date.fromisoformat(effective_from),
                    effective_until=date.fromisoformat(effective_until),
                    last_application_date=date(2026, 1, 1),
                )
            }
        )
        result = evaluate(updated, rules, sources)
        if expected_code is None:
            assert result.gates_passed
        else:
            assert has_issue(result, expected_code, scheme.scheme_id)

    source_cases = [
        ("2026-06-16", "2026-12-31", EligibilityGateIssueCode.SOURCE_NOT_YET_EFFECTIVE),
        ("2026-06-15", "2026-12-31", None),
        ("2026-01-01", "2026-06-15", None),
        ("2026-01-01", "2026-06-14", EligibilityGateIssueCode.SOURCE_EXPIRED),
    ]
    for effective_from, effective_until, expected_code in source_cases:
        updated_source = make_source(effective_from=effective_from, effective_until=effective_until)
        result = evaluate(scheme, rules, [updated_source])
        if expected_code is None:
            assert result.gates_passed
        else:
            assert has_issue(result, expected_code, updated_source.source_id)


@pytest.mark.parametrize(
    ("record_type", "missing_policy"),
    [
        (record_type, policy)
        for record_type in ("scheme", "rule", "source")
        for policy in (MissingEffectiveDatePolicy.UNKNOWN, MissingEffectiveDatePolicy.UNBOUNDED)
    ],
)
def test_missing_effective_date_bounds_follow_explicit_policy(record_type, missing_policy) -> None:
    scheme, rules, sources = valid_bundle()
    if record_type == "scheme":
        scheme = make_scheme(effective_from=None)
    elif record_type == "rule":
        rules[0] = make_rule(effective_from=None)
    else:
        sources[0] = make_source(effective_from=None)
    result = evaluate(
        scheme,
        rules,
        sources,
        policy=EligibilityGatePolicy(timedelta(days=30), missing_policy),
    )
    if missing_policy is MissingEffectiveDatePolicy.UNKNOWN:
        assert result.gates_passed is False
        record_id = {
            "scheme": scheme.scheme_id,
            "rule": rules[0].rule_id,
            "source": sources[0].source_id,
        }[record_type]
        assert has_issue(result, EligibilityGateIssueCode.MISSING_EFFECTIVE_DATES, record_id)
    else:
        assert result.gates_passed is True


def test_empty_rule_references_with_unexpected_rules_are_blocked():
    scheme, rules, sources = valid_bundle()
    scheme = scheme.model_copy(update={"eligibility_rule_ids": []})
    result = evaluate(scheme, rules, sources)
    assert result.outcome is EvaluationOutcome.UNKNOWN
    assert result.gates_passed is False
    assert has_issue(result, EligibilityGateIssueCode.INVALID_OR_INCOMPLETE_RULE_SET)


def test_no_rules_with_empty_references_passes_gates_but_aggregates_to_unknown():
    scheme, _, sources = valid_bundle()
    scheme = scheme.model_copy(update={"eligibility_rule_ids": []})
    result = evaluate(scheme, [], sources)
    assert result.gates_passed is True
    assert result.outcome is EvaluationOutcome.UNKNOWN
    assert result.scheme_result is not None
    assert result.scheme_result.reason_code is SchemeEvaluationReason.NO_ELIGIBILITY_RULES_DEFINED


@pytest.mark.parametrize("max_age", [timedelta(0), timedelta(seconds=-1)])
def test_non_positive_freshness_policy_blocks(max_age):
    scheme, rules, sources = valid_bundle()
    result = evaluate(
        scheme,
        rules,
        sources,
        policy=EligibilityGatePolicy(max_age, MissingEffectiveDatePolicy.UNBOUNDED),
    )
    assert result.outcome is EvaluationOutcome.UNKNOWN
    assert has_issue(result, EligibilityGateIssueCode.INVALID_FRESHNESS_POLICY, scheme.scheme_id)


def test_policy_requires_explicit_values_and_unknown_policy_option_fails_closed():
    with pytest.raises(TypeError):
        EligibilityGatePolicy()  # type: ignore[call-arg]
    scheme, rules, sources = valid_bundle()
    malformed_policy = EligibilityGatePolicy(
        timedelta(days=30), "unexpected"  # type: ignore[arg-type]
    )
    result = evaluate(scheme, rules, sources, policy=malformed_policy)
    assert has_issue(result, EligibilityGateIssueCode.INVALID_FRESHNESS_POLICY, scheme.scheme_id)


def test_invalid_evaluation_timestamp_and_date_block():
    scheme, rules, sources = valid_bundle()
    result = evaluate(scheme, rules, sources, evaluated_at=datetime(2026, 6, 15, 12))
    assert has_issue(result, EligibilityGateIssueCode.INVALID_EVALUATION_TIMESTAMP, scheme.scheme_id)
    assert result.scheme_result is None

    result = evaluate(scheme, rules, sources, evaluation_date=EVALUATED_AT)
    assert has_issue(result, EligibilityGateIssueCode.INVALID_EVALUATION_DATE, scheme.scheme_id)


def test_gate_failure_never_calls_aggregator(monkeypatch):
    scheme, rules, sources = valid_bundle()
    scheme = scheme.model_copy(update={"verification_status": SchemeVerificationStatus.IN_REVIEW})
    monkeypatch.setattr(gate_module, "evaluate_scheme", lambda *args: pytest.fail("aggregator called"))
    result = evaluate(scheme, rules, sources)
    assert result.gates_passed is False
    assert result.scheme_result is None


def test_all_gates_passing_calls_aggregator(monkeypatch):
    scheme, rules, sources = valid_bundle()
    sentinel = SchemeEvaluationResult(
        scheme_id=scheme.scheme_id,
        outcome=EvaluationOutcome.PASS,
        reason_code=SchemeEvaluationReason.ALL_GROUPS_PASSED,
        group_results=(),
    )
    calls = []

    def fake_aggregator(received_scheme, received_rules, applicant):
        calls.append((received_scheme, received_rules, applicant))
        return sentinel

    monkeypatch.setattr(gate_module, "evaluate_scheme", fake_aggregator)
    result = evaluate(scheme, rules, sources, applicant={"private": "applicant-value"})
    assert len(calls) == 1
    assert result.gates_passed is True
    assert result.scheme_result is sentinel
    assert result.outcome is EvaluationOutcome.PASS
    assert "applicant-value" not in repr(result)


@pytest.mark.parametrize(
    ("applicant", "expected"),
    [
        ({"age_years": 25}, EvaluationOutcome.PASS),
        ({"age_years": 10}, EvaluationOutcome.FAIL),
        ({}, EvaluationOutcome.UNKNOWN),
    ],
    ids=["pass-preserved", "fail-preserved", "applicant-unknown-preserved"],
)
def test_gated_aggregation_preserves_outcome(applicant, expected):
    result = evaluate(applicant=applicant)
    assert result.gates_passed is True
    assert result.outcome is expected
    assert result.scheme_result is not None
    assert result.scheme_result.outcome is expected


def test_gate_issues_and_identifiers_are_stable_and_inputs_unchanged():
    scheme, rules, sources = valid_bundle()
    rules.append(make_rule(rule_id="RULE-KA-0002", source_ids=["SRC-KA-0002"]))
    scheme = scheme.model_copy(
        update={"eligibility_rule_ids": ["RULE-KA-0002", "RULE-KA-0001"]}
    )
    sources.append(make_source(source_id="SRC-KA-0002", verification_status="in_review"))
    rules[0] = rules[0].model_copy(
        update={"verification_status": RuleVerificationStatus.IN_REVIEW}
    )
    applicant = {"age_years": "private-applicant-value"}
    before = (
        scheme.model_dump(mode="json"),
        [rule.model_dump(mode="json") for rule in rules],
        [source.model_dump(mode="json") for source in sources],
        copy.deepcopy(applicant),
        [rule.rule_id for rule in rules],
        [source.source_id for source in sources],
    )

    first = evaluate(scheme, rules, sources, applicant)
    second = evaluate(scheme, list(reversed(rules)), list(reversed(sources)), applicant)

    assert first == second
    assert first.rule_ids == ("RULE-KA-0001", "RULE-KA-0002")
    assert first.source_ids == ("SRC-KA-0001", "SRC-KA-0002")
    assert list(first.issues) == sorted(
        first.issues,
        key=lambda issue: (issue.record_type.value, issue.record_id, issue.reason_code.value),
    )
    assert all(isinstance(issue.record_type, GateRecordType) for issue in first.issues)
    assert "private-applicant-value" not in repr(first)
    after = (
        scheme.model_dump(mode="json"),
        [rule.model_dump(mode="json") for rule in rules],
        [source.model_dump(mode="json") for source in sources],
        applicant,
        [rule.rule_id for rule in rules],
        [source.source_id for source in sources],
    )
    assert before == after
