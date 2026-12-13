from __future__ import annotations

import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Event
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import QueuePool

from app.core.config import Settings
from app.db.base import Base
from app.db.models import EligibilityRuleORM, SchemeORM, SourceORM
from app.db.repositories import EligibilityRuleRepository, SchemeRepository, SourceRepository
from app.db.session import get_db_session
from app.main import create_app
from app.schemas.knowledge_base import EligibilityRuleRecord, GroupOperator, RuleOperator, SchemeRecord, SourceRecord
from app.schemas.applicant_facts import ApplicantFact, ApplicantFacts
from app.schemas.knowledge_base import (
    CriterionDisposition, InventoryAttestation, PolicyClassification,
    PolicyCriterion, PolicyScope, PolicyScopeInventory, PolicyVertical,
)
from app.schemas.knowledge_base.policy_inventory import EligibilityPolicyInventory, criteria_digest


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
FIXTURES = REPOSITORY_ROOT / "knowledge-base" / "examples" / "synthetic"
FIXED_NOW = datetime(2026, 12, 10, 18, 45, tzinfo=timezone.utc)


def _fixture(path: str) -> dict[str, Any]:
    return json.loads((FIXTURES / path).read_text(encoding="utf-8"))


def _records(
    *,
    rule_count: int = 1,
    scheme_id: str = "SCH-KA-0001",
    rule_ids: list[str] | None = None,
    source_ids: list[str] | None = None,
) -> tuple[SchemeRecord, list[EligibilityRuleRecord], SourceRecord]:
    source_id = "SRC-KA-0001"
    rules_data: list[dict[str, Any]] = []
    ids = rule_ids if rule_ids is not None else [f"RULE-KA-{index:04d}" for index in range(1, rule_count + 1)]
    for index, rule_id in enumerate(ids, start=1):
        rule_data = _fixture("eligibility-rules/RULE-KA-0001.json")
        rule_data.update(
            rule_id=rule_id,
            scheme_id=scheme_id,
            group_id=f"GROUP_{index}",
            group_operator="all_of",
            criterion_id=f"criterion_{index}",
            field="applicant.age_years",
            source_ids=[source_id],
            verification_status="reviewed",
            reviewed_at="2026-01-01T00:00:00Z",
            reviewed_by="test-reviewer",
            effective_from="2020-01-01",
            effective_until="2099-12-31",
            rule_version=index,
            policy_scope="scheme_wide",
            minimum_evidence_level="officially_verified",
            fact_max_age_days=30,
        )
        rules_data.append(rule_data)

    scheme_data = _fixture("schemes/SCH-KA-0001.json")
    criteria = [PolicyCriterion(
        criterion_id=item["criterion_id"], classification=PolicyClassification.MANDATORY_ELIGIBILITY,
        disposition=CriterionDisposition.IMPLEMENTED, source_ids=[source_id], rule_ids=[item["rule_id"]],
        reviewed_at="2026-01-01T00:00:00Z", reviewed_by="test-reviewer",
    ) for item in rules_data]
    def scope(scope_name: str, values: list[PolicyCriterion]) -> PolicyScopeInventory:
        return PolicyScopeInventory(status="complete", version=1, criteria=values, attestation_history=[InventoryAttestation(
            version=1, scope=scope_name, criteria_snapshot=values, criteria_digest=criteria_digest(values),
            attested_at="2026-01-01T00:00:00Z", attested_by="test-reviewer",
        )])
    inventory = EligibilityPolicyInventory(
        scheme_wide=scope("scheme_wide", criteria),
        verticals={PolicyVertical(name): scope(name, []) for name in ("blc", "ahp", "arh", "iss")},
    )
    scheme_data.update(
        scheme_id=scheme_id,
        eligibility_rule_ids=ids,
        source_ids=source_ids if source_ids is not None else [source_id],
        benefits=[],
        required_documents=[],
        application_steps=[],
        validity={"effective_from": "2020-01-01", "effective_until": "2099-12-31", "last_application_date": None},
        verification_status="reviewed",
        last_verified_at="2026-01-01T00:00:00Z",
        reviewed_by="test-reviewer",
        policy_inventory=inventory.model_dump(mode="json"),
    )
    source_data = _fixture("sources/SRC-KA-0001.json")
    source_data.update(
        verification_status="verified",
        reviewed_at="2026-01-01T00:00:00Z",
        reviewed_by="test-reviewer",
        effective_from="2020-01-01",
        effective_until="2099-12-31",
        last_checked_at=(FIXED_NOW - timedelta(days=1)).isoformat(),
    )
    scheme = SchemeRecord.model_validate(scheme_data)
    rules = [EligibilityRuleRecord.model_validate(item) for item in rules_data]
    source = SourceRecord.model_validate(source_data)
    return scheme, rules, source


@pytest.fixture
def api(tmp_path: Path):
    database_url = f"sqlite:///{(tmp_path / 'eligibility-api.db').as_posix()}"
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=database_url,
        eligibility_api_enabled=True,
        eligibility_max_source_age_days=30,
        eligibility_missing_effective_date_policy="unknown",
        eligibility_policy_reviewers=["test-reviewer"],
    )
    app = create_app(settings)
    def trusted_fact_provider(scheme_id: str, vertical: PolicyVertical, facts: ApplicantFacts) -> ApplicantFacts:
        return ApplicantFacts(facts={key: ApplicantFact(
            fact_id=fact.fact_id, value=fact.value, provenance="officially_verified",
            verification_status="verified", evidence_reference=f"evidence:test:{scheme_id}:{key}",
            verified_at=FIXED_NOW - timedelta(days=1), verified_by="test-verifier",
        ) for key, fact in facts.facts.items()})
    app.state.applicant_fact_provider = trusted_fact_provider
    from app.services.attestation_verifier import StaticTestAttestationVerifier
    app.state.attestation_verifier = StaticTestAttestationVerifier(environment="test")
    from app.db.session import create_engine_for_url

    engine = create_engine_for_url(database_url)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_session():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_session
    client = TestClient(app, raise_server_exceptions=False)
    try:
        yield client, app, factory, engine
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def _seed(factory: sessionmaker[Session], scheme: SchemeRecord, rules: list[EligibilityRuleRecord], sources: list[SourceRecord]) -> None:
    with factory.begin() as session:
        SchemeRepository(session).create(scheme)
        for source in sources:
            SourceRepository(session).create(source)
        for rule in rules:
            EligibilityRuleRepository(session).create(rule)


def _evaluate(client: TestClient, scheme_id: str = "SCH-KA-0001", applicant: object | None = None):
    if applicant is None:
        payload = {"vertical": "blc", "facts": {"age_years": {"fact_id": "age_years", "value": 25}}}
    elif isinstance(applicant, dict) and "vertical" in applicant:
        payload = applicant
    elif isinstance(applicant, dict):
        raw = applicant.get("applicant", applicant)
        payload = {"vertical": "blc", "facts": {key: {"fact_id": key, "value": value} for key, value in raw.items()}}
    else:
        payload = applicant
    return client.post(
        f"/api/v1/schemes/{scheme_id}/eligibility/evaluate",
        json=payload,
    )


def _track_query_only_cleanup(monkeypatch):
    import app.api.routes.eligibility as route

    cleanup_observations: list[dict[str, Any]] = []
    read_connection_ids: list[int] = []
    restore = route._restore_query_only_on_checkin
    repository_get = SchemeRepository.get

    def observe_restore(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        try:
            before_restore = cursor.execute("PRAGMA query_only").fetchone()[0]
        finally:
            cursor.close()
        transaction_active_before_restore = dbapi_connection.in_transaction
        dbapi_connection_id = id(dbapi_connection)
        restore(dbapi_connection, connection_record)
        cursor = dbapi_connection.cursor()
        try:
            after_restore = cursor.execute("PRAGMA query_only").fetchone()[0]
        finally:
            cursor.close()
        cleanup_observations.append(
            {
                "connection_id": dbapi_connection_id,
                "before_restore": before_restore,
                "transaction_active_before_restore": transaction_active_before_restore,
                "after_restore": after_restore,
                "transaction_active_after_restore": dbapi_connection.in_transaction,
            }
        )

    def record_reader_connection(repository, scheme_id):
        connection = repository.session.connection()
        read_connection_ids.append(id(connection.connection.driver_connection))
        return repository_get(repository, scheme_id)

    monkeypatch.setattr(route, "_restore_query_only_on_checkin", observe_restore)
    monkeypatch.setattr(SchemeRepository, "get", record_reader_connection)
    return cleanup_observations, read_connection_ids


def test_complete_dataset_returns_typed_result_and_provenance(api) -> None:
    client, _, factory, _ = api
    scheme, rules, source = _records()
    _seed(factory, scheme, rules, [source])

    response = _evaluate(client)

    assert response.status_code == 200
    body = response.json()
    assert body["scheme_id"] == scheme.scheme_id
    assert body["outcome"] == "pass"
    assert body["gates_passed"] is True
    assert body["issues"] == []
    assert body["rule_ids"] == [rules[0].rule_id]
    assert body["source_ids"] == [source.source_id]
    condition = body["scheme_result"]["group_results"][0]["condition_results"][0]
    assert condition["rule_id"] == rules[0].rule_id
    assert condition["criterion_id"] == rules[0].criterion_id
    assert condition["source_ids"] == [source.source_id]
    assert condition["rule_version"] == rules[0].rule_version
    assert body["authoritative"] is True
    assert body["vertical"] == "blc"
    assert body["scheme_result"]["authoritative"] is False


def test_client_facts_without_trusted_provider_remain_self_declared(api) -> None:
    client, app, factory, _ = api
    scheme, rules, source = _records()
    _seed(factory, scheme, rules, [source])
    del app.state.applicant_fact_provider
    response = _evaluate(client)
    assert response.status_code == 200
    body = response.json()
    assert body["outcome"] == "unknown"
    assert body["authoritative"] is False
    assert any(issue["reason_code"] == "fact_not_verified" for issue in body["issues"])


def test_client_cannot_forge_fact_provenance_or_verifier(api) -> None:
    client, _, _, _ = api
    response = _evaluate(client, applicant={"vertical": "blc", "facts": {
        "age_years": {"fact_id": "age_years", "value": "sentinel-content", "provenance": "officially_verified", "verified_by": "government"}
    }})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"
    assert "sentinel-content" not in response.text
    assert "government" not in response.text


def test_api_does_not_apply_any_of_across_distinct_mandatory_criteria(api) -> None:
    client, _, factory, _ = api
    scheme, rules, source = _records(rule_count=2)
    rules[0] = rules[0].model_copy(update={"group_id": "MIXED", "group_operator": GroupOperator.ANY_OF})
    rules[1] = rules[1].model_copy(update={
        "group_id": "MIXED", "group_operator": GroupOperator.ANY_OF,
        "operator": RuleOperator.EQUALS, "expected_value": 17,
    })
    _seed(factory, scheme, rules, [source])
    response = _evaluate(client, applicant={"vertical": "blc", "facts": {
        "age_years": {"fact_id": "age_years", "value": 17},
    }})
    assert response.status_code == 200
    body = response.json()
    assert body["outcome"] == "unknown"
    assert body["authoritative"] is False
    assert any(issue["reason_code"] == "policy_rule_mapping_invalid" for issue in body["issues"])


def test_api_preference_facts_do_not_change_mandatory_eligibility(api) -> None:
    client, _, factory, _ = api
    scheme, rules, source = _records()
    preference = PolicyCriterion(
        criterion_id="priority_group", classification=PolicyClassification.PREFERENCE,
        disposition=CriterionDisposition.UNRESOLVED, source_ids=[source.source_id],
        reviewed_at="2026-01-01T00:00:00Z", reviewed_by="test-reviewer",
    )
    criteria = [*scheme.policy_inventory.scheme_wide.criteria, preference]
    scope = PolicyScopeInventory(
        status="complete", version=scheme.policy_inventory.scheme_wide.version, criteria=criteria,
        attestation_history=[InventoryAttestation(
            version=scheme.policy_inventory.scheme_wide.version, scope=PolicyScope.SCHEME_WIDE,
            criteria_snapshot=criteria, criteria_digest=criteria_digest(criteria),
            attested_at="2026-01-01T00:00:00Z", attested_by="test-reviewer",
        )],
    )
    scheme = scheme.model_copy(update={
        "policy_inventory": scheme.policy_inventory.model_copy(update={"scheme_wide": scope}),
    })
    _seed(factory, scheme, rules, [source])
    outcomes = []
    for preference_value in (False, True):
        response = _evaluate(client, applicant={"vertical": "blc", "facts": {
            "age_years": {"fact_id": "age_years", "value": 25},
            "priority_preference": {"fact_id": "priority_preference", "value": preference_value},
        }})
        assert response.status_code == 200
        outcomes.append((response.json()["outcome"], response.json()["authoritative"]))
    assert outcomes == [("pass", True), ("pass", True)]


def test_legacy_raw_dictionary_is_rejected_with_stable_code(api) -> None:
    client, _, _, _ = api
    response = client.post("/api/v1/schemes/SCH-KA-0001/eligibility/evaluate", json={"applicant": {"age_years": 25}})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "unsupported_legacy_input"


def test_missing_scheme_returns_structured_404(api) -> None:
    client, _, _, _ = api
    response = _evaluate(client, "SCH-KA-9999")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_missing_rule_and_source_return_unknown_from_gate(api) -> None:
    client, _, factory, _ = api
    scheme, rules, source = _records()
    scheme = scheme.model_copy(update={"eligibility_rule_ids": ["RULE-KA-9999"]})
    rules[0] = rules[0].model_copy(update={"source_ids": ["SRC-KA-9999"]})
    _seed(factory, scheme, rules, [])

    response = _evaluate(client)

    body = response.json()
    assert body["outcome"] == "unknown"
    assert body["gates_passed"] is False
    assert body["scheme_result"] is None
    assert {issue["record_id"] for issue in body["issues"]} >= {
        "RULE-KA-9999", "SRC-KA-0001", "SRC-KA-9999"
    }


def test_gate_failure_does_not_include_aggregator_result(api, monkeypatch) -> None:
    client, _, factory, _ = api
    scheme, rules, source = _records()
    scheme_data = scheme.model_dump(mode="json")
    scheme_data.update(verification_status="unverified", last_verified_at=None, reviewed_by=None)
    scheme = SchemeRecord.model_validate(scheme_data)
    _seed(factory, scheme, rules, [source])

    import app.services.eligibility_gate as gate

    aggregator_calls: list[bool] = []

    def unexpected_aggregation(*args, **kwargs):
        aggregator_calls.append(True)
        raise AssertionError("aggregator must not run after a failed gate")

    monkeypatch.setattr(gate, "evaluate_scheme", unexpected_aggregation)
    response = _evaluate(client)
    body = response.json()
    assert body["outcome"] == "unknown"
    assert body["gates_passed"] is False
    assert body["scheme_result"] is None
    assert aggregator_calls == []


def test_applicant_is_not_echoed_or_persisted_and_database_is_unchanged(api) -> None:
    client, _, factory, _ = api
    scheme, rules, source = _records()
    _seed(factory, scheme, rules, [source])
    sentinel = "private-applicant-sentinel"
    with factory() as session:
        before = (
            session.scalar(select(func.count()).select_from(SchemeORM)),
            session.scalar(select(func.count()).select_from(SourceORM)),
            session.scalar(select(func.count()).select_from(EligibilityRuleORM)),
        )

    response = _evaluate(client, applicant={"applicant": {"age_years": 25, "name": sentinel}})
    assert response.status_code == 200
    assert sentinel not in response.text
    with factory() as session:
        after = (
            session.scalar(select(func.count()).select_from(SchemeORM)),
            session.scalar(select(func.count()).select_from(SourceORM)),
            session.scalar(select(func.count()).select_from(EligibilityRuleORM)),
        )
        payloads = [row.payload for model in (SchemeORM, SourceORM, EligibilityRuleORM) for row in session.scalars(select(model))]
    assert before == after
    assert sentinel not in json.dumps(payloads)


def test_malformed_applicant_body_is_sanitized(api) -> None:
    client, _, _, _ = api
    sentinel = "private-invalid-body-sentinel"
    response = _evaluate(client, applicant=[sentinel])
    assert response.status_code == 422
    assert sentinel not in response.text
    assert response.json()["error"]["code"] == "invalid_request"


def test_unexpected_database_exception_returns_sanitized_500(api) -> None:
    client, app, _, _ = api
    sentinel = "private-database-error-sentinel"

    class BrokenSession:
        def get(self, *args, **kwargs):
            raise RuntimeError(sentinel)

    def broken_session():
        yield BrokenSession()

    app.dependency_overrides[get_db_session] = broken_session
    response = _evaluate(client)
    assert response.status_code == 500
    assert sentinel not in response.text
    assert "Traceback" not in response.text


def test_disabled_and_forbidden_environment_return_503(tmp_path: Path) -> None:
    assert Settings(_env_file=None).eligibility_api_enabled is False
    for environment, enabled in (("development", False), ("production", True), ("staging", True)):
        settings = Settings(
            _env_file=None,
            environment=environment,
            database_url=f"sqlite:///{(tmp_path / f'{environment}.db').as_posix()}",
            eligibility_api_enabled=enabled,
            eligibility_max_source_age_days=30,
            eligibility_missing_effective_date_policy="unknown",
        )
        response = TestClient(create_app(settings), raise_server_exceptions=False).post(
            "/api/v1/schemes/SCH-KA-0001/eligibility/evaluate", json={"vertical": "blc", "facts": {}}
        )
        assert response.status_code == 503


def test_missing_policy_returns_503_without_database_access(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=f"sqlite:///{(tmp_path / 'not-created.db').as_posix()}",
        eligibility_api_enabled=True,
    )
    response = TestClient(create_app(settings), raise_server_exceptions=False).post(
        "/api/v1/schemes/SCH-KA-0001/eligibility/evaluate", json={"vertical": "blc", "facts": {}}
    )
    assert response.status_code == 503
    assert not (tmp_path / "not-created.db").exists()


def test_invalid_policy_settings_are_rejected() -> None:
    with pytest.raises(ValueError):
        Settings(_env_file=None, eligibility_max_source_age_days=0)
    with pytest.raises(ValueError):
        Settings(_env_file=None, eligibility_evaluation_timezone="Not/A_Zone")
    with pytest.raises(ValueError):
        Settings(_env_file=None, eligibility_missing_effective_date_policy="sometimes")


def test_unknown_applicant_value_remains_unknown(api) -> None:
    client, _, factory, _ = api
    scheme, rules, source = _records()
    _seed(factory, scheme, rules, [source])
    response = _evaluate(client, applicant={"applicant": {"age_years": "not-an-integer"}})
    assert response.status_code == 200
    assert response.json()["outcome"] == "unknown"
    assert response.json()["gates_passed"] is False


def test_api_uses_one_aware_timestamp_for_local_evaluation_date(api, monkeypatch) -> None:
    client, _, factory, _ = api
    scheme, rules, source = _records()
    _seed(factory, scheme, rules, [source])
    import app.api.routes.eligibility as route

    calls: list[tuple[object, object]] = []

    class FrozenDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            calls.append((cls, tz))
            return FIXED_NOW

    monkeypatch.setattr(route, "datetime", FrozenDateTime)
    response = _evaluate(client)
    assert response.status_code == 200
    assert len(calls) == 1
    assert calls[0][1] is timezone.utc
    assert response.json()["evaluated_at"] == FIXED_NOW.isoformat().replace("+00:00", "Z")
    assert response.json()["evaluation_date"] == "2026-12-11"


def test_all_scheme_rules_are_loaded_past_default_page_size(api) -> None:
    client, _, factory, _ = api
    ids = [f"RULE-KA-{index:04d}" for index in range(1, 102)]
    scheme, rules, source = _records(rule_ids=ids)
    _seed(factory, scheme, rules, [source])
    response = _evaluate(client)
    assert response.status_code == 200
    body = response.json()
    assert len(body["rule_ids"]) == 101
    assert len(body["scheme_result"]["group_results"]) == 101
    assert all(len(group["condition_results"]) == 1 for group in body["scheme_result"]["group_results"])


def test_referenced_cross_scheme_rule_is_preserved_for_gate_validation(api) -> None:
    client, _, factory, _ = api
    scheme, rules, source = _records()
    other_scheme, _, _ = _records(scheme_id="SCH-KA-0002", rule_ids=[])
    other_rule_data = _fixture("eligibility-rules/RULE-KA-0001.json")
    other_rule_data.update(
        rule_id="RULE-KA-0002",
        scheme_id=other_scheme.scheme_id,
        source_ids=["SRC-KA-0002"],
        verification_status="reviewed",
        reviewed_at="2026-01-01T00:00:00Z",
        reviewed_by="test-reviewer",
        effective_from="2020-01-01",
        effective_until="2099-12-31",
    )
    cross_rule = EligibilityRuleRecord.model_validate(other_rule_data)
    scheme = scheme.model_copy(update={"eligibility_rule_ids": [rules[0].rule_id, cross_rule.rule_id]})
    other_source_data = _fixture("sources/SRC-KA-0001.json")
    other_source_data.update(
        source_id="SRC-KA-0002",
        verification_status="verified",
        reviewed_at="2026-01-01T00:00:00Z",
        reviewed_by="test-reviewer",
        last_checked_at=(FIXED_NOW - timedelta(days=1)).isoformat(),
        effective_from="2020-01-01",
        effective_until="2099-12-31",
    )
    other_source = SourceRecord.model_validate(other_source_data)
    with factory.begin() as session:
        SchemeRepository(session).create(other_scheme)
        SchemeRepository(session).create(scheme)
        SourceRepository(session).create(source)
        SourceRepository(session).create(other_source)
        EligibilityRuleRepository(session).create(rules[0])
        EligibilityRuleRepository(session).create(cross_rule)

    response = _evaluate(client)
    body = response.json()
    assert body["outcome"] == "unknown"
    assert "RULE-KA-0002" in body["rule_ids"]
    assert "SRC-KA-0002" in body["source_ids"]
    assert any(issue["record_id"] == "RULE-KA-0002" for issue in body["issues"])


def test_evaluation_uses_one_sqlite_read_snapshot_during_concurrent_update(api, monkeypatch) -> None:
    client, _, factory, engine = api
    with engine.connect() as connection:
        journal_mode = connection.exec_driver_sql("PRAGMA journal_mode=WAL").scalar_one()
    assert journal_mode.lower() == "wal"

    scheme, rules, source = _records()
    _seed(factory, scheme, rules, [source])
    scheme_loaded = Event()
    resume_evaluation = Event()
    reader_connection_ids: list[int] = []
    repository_get = SchemeRepository.get

    def pause_after_scheme_read(repository, requested_scheme_id: str):
        connection = repository.session.connection()
        assert connection.connection.driver_connection.in_transaction
        assert connection.exec_driver_sql("PRAGMA query_only").scalar_one() == 1
        reader_connection_ids.append(id(connection.connection.driver_connection))
        record = repository_get(repository, requested_scheme_id)
        if requested_scheme_id == scheme.scheme_id:
            scheme_loaded.set()
            if not resume_evaluation.wait(timeout=10):
                raise TimeoutError("concurrent writer did not finish in time")
        return record

    monkeypatch.setattr(SchemeRepository, "get", pause_after_scheme_read)
    with ThreadPoolExecutor(max_workers=1) as executor:
        response_future = executor.submit(_evaluate, client)
        try:
            assert scheme_loaded.wait(timeout=10), "evaluation did not load the scheme"
            with factory.begin() as writer_session:
                writer_connection_id = id(
                    writer_session.connection().connection.driver_connection
                )
                assert reader_connection_ids
                assert writer_connection_id != reader_connection_ids[0]
                current_source = SourceRepository(writer_session).get(source.source_id)
                unavailable_data = current_source.model_dump(mode="json")
                unavailable_data["verification_status"] = "unavailable"
                SourceRepository(writer_session).update(SourceRecord.model_validate(unavailable_data))
        finally:
            resume_evaluation.set()

        response = response_future.result(timeout=15)

    assert response.status_code == 200
    assert response.json()["outcome"] == "pass"
    assert response.json()["gates_passed"] is True
    assert response.json()["issues"] == []
    with factory() as verify_session:
        persisted_source = SourceRepository(verify_session).get(source.source_id)
    assert persisted_source.verification_status.value == "unavailable"


@pytest.mark.parametrize("previous_query_only", [0, 1])
@pytest.mark.parametrize("request_case", ["success", "not_found", "gate_failure", "exception"])
def test_query_only_restores_after_transaction_end_on_same_connection(
    api, monkeypatch, previous_query_only: int, request_case: str
) -> None:
    client, app, factory, engine = api
    if request_case != "not_found":
        scheme, rules, source = _records()
        if request_case == "gate_failure":
            scheme_data = scheme.model_dump(mode="json")
            scheme_data.update(
                verification_status="unverified", last_verified_at=None, reviewed_by=None
            )
            scheme = SchemeRecord.model_validate(scheme_data)
        _seed(factory, scheme, rules, [source])

    def set_previous_setting(dbapi_connection, connection_record, connection_proxy):
        del connection_record, connection_proxy
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute(f"PRAGMA query_only={'ON' if previous_query_only else 'OFF'}")
        finally:
            cursor.close()

    event.listen(engine.pool, "checkout", set_previous_setting)
    cleanup_observations, read_connection_ids = _track_query_only_cleanup(monkeypatch)

    if request_case == "exception":
        def unexpected_rule_read(repository, **kwargs):
            raise RuntimeError("private query failure")

        monkeypatch.setattr(EligibilityRuleRepository, "list", unexpected_rule_read)

    response = _evaluate(client, "SCH-KA-9999" if request_case == "not_found" else "SCH-KA-0001")

    expected_status = {
        "success": 200,
        "not_found": 404,
        "gate_failure": 200,
        "exception": 500,
    }[request_case]
    assert response.status_code == expected_status
    assert len(cleanup_observations) == 1
    assert len(read_connection_ids) == 1
    cleanup = cleanup_observations[0]
    assert cleanup["connection_id"] == read_connection_ids[0]
    assert cleanup["before_restore"] == 1
    assert cleanup["transaction_active_before_restore"] is False
    assert cleanup["after_restore"] == previous_query_only
    assert cleanup["transaction_active_after_restore"] is False
    if request_case == "gate_failure":
        assert response.json()["outcome"] == "unknown"
        assert response.json()["gates_passed"] is False
    if request_case == "exception":
        assert response.json()["error"]["code"] == "internal_error"


@pytest.mark.parametrize(
    "failure_mode", ["restore_only", "invalidate_event", "close_event", "dbapi_close"]
)
def test_failed_query_only_restore_discards_connection_and_returns_pool_record(
    tmp_path: Path, monkeypatch, failure_mode: str
) -> None:
    database_url = f"sqlite:///{(tmp_path / 'restore-failure.db').as_posix()}"
    engine = create_engine(
        database_url,
        poolclass=QueuePool,
        pool_size=1,
        max_overflow=0,
        pool_timeout=1,
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection, connection_record):
        del connection_record
        dbapi_connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=database_url,
        eligibility_api_enabled=True,
        eligibility_max_source_age_days=30,
        eligibility_missing_effective_date_policy="unknown",
    )
    app = create_app(settings)

    def override_session():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_session
    scheme, rules, source = _records()
    _seed(factory, scheme, rules, [source])

    import app.api.routes.eligibility as route

    attempted_restore_ids: list[int] = []
    original_dbapi_connections: list[sqlite3.Connection] = []
    callback_records: list[Any] = []
    callback_returned: list[bool] = []
    original_restore_callback = route._restore_query_only_on_checkin

    def fail_restore(dbapi_connection, previous_setting):
        attempted_restore_ids.append(id(dbapi_connection))
        original_dbapi_connections.append(dbapi_connection)
        assert previous_setting == 0
        raise sqlite3.OperationalError("simulated query_only restoration failure")

    def observe_checkin(dbapi_connection, connection_record):
        callback_records.append(connection_record)
        original_restore_callback(dbapi_connection, connection_record)
        callback_returned.append(True)
        assert route._QUERY_ONLY_PREVIOUS_SETTING not in connection_record.info

    def fail_invalidate(dbapi_connection, connection_record, error):
        del connection_record, error
        if any(dbapi_connection is item for item in original_dbapi_connections):
            raise RuntimeError("simulated pool invalidation listener failure")

    def fail_close(dbapi_connection, connection_record):
        del connection_record
        if any(dbapi_connection is item for item in original_dbapi_connections):
            raise RuntimeError("simulated pool close listener failure")

    monkeypatch.setattr(route, "_set_query_only_setting", fail_restore)
    monkeypatch.setattr(route, "_restore_query_only_on_checkin", observe_checkin)
    if failure_mode == "invalidate_event":
        event.listen(engine.pool, "invalidate", fail_invalidate)
    if failure_mode in {"close_event", "dbapi_close"}:
        event.listen(engine.pool, "close", fail_close)
    if failure_mode == "dbapi_close":
        monkeypatch.setattr(
            route,
            "_close_uncertain_dbapi_connection",
            lambda dbapi_connection: (_ for _ in ()).throw(
                OSError("simulated DBAPI close failure")
            ),
        )

    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            response = _evaluate(
                client,
                applicant={
                    "applicant": {
                        "age_years": 25,
                        "name": "cleanup-private-applicant-sentinel",
                    }
                },
            )

        assert response.status_code == 500
        assert response.json()["error"]["code"] == "http_error"
        assert "simulated" not in response.text
        assert "cleanup-private-applicant-sentinel" not in response.text
        assert len(attempted_restore_ids) == 1
        assert callback_returned == [True]
        assert len(callback_records) == 1
        record = callback_records[0]
        assert record.dbapi_connection is None
        assert engine.pool.checkedout() == 0

        with engine.connect() as connection:
            fresh_dbapi_connection = connection.connection.driver_connection
            assert id(fresh_dbapi_connection) != attempted_restore_ids[0]
            assert connection.exec_driver_sql("PRAGMA query_only").scalar_one() == 0
            assert route._QUERY_ONLY_PREVIOUS_SETTING not in connection.info
        assert engine.pool.checkedout() == 0
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
        for dbapi_connection in original_dbapi_connections:
            try:
                dbapi_connection.close()
            except sqlite3.Error:
                pass


@pytest.mark.parametrize("origin", ["http://localhost:5173", "http://127.0.0.1:5173"])
def test_cors_post_preflight_allows_configured_origins_only(api, origin: str) -> None:
    client, _, _, _ = api
    allowed = client.options(
        "/api/v1/schemes/SCH-KA-0001/eligibility/evaluate",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert allowed.status_code == 200
    assert allowed.headers["access-control-allow-origin"] == origin
    assert "POST" in allowed.headers["access-control-allow-methods"]
    assert "content-type" in allowed.headers["access-control-allow-headers"].lower()
    assert allowed.headers.get("access-control-allow-credentials") is None

    rejected = client.options(
        "/api/v1/schemes/SCH-KA-0001/eligibility/evaluate",
        headers={
            "Origin": "https://unapproved.example",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert rejected.headers.get("access-control-allow-origin") is None


def test_health_endpoint_remains_available(api) -> None:
    client, _, _, _ = api
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"
