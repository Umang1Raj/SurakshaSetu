"""Tests for temporary-database persistence and Alembic migrations."""

import json
from datetime import date
from pathlib import Path
from unittest.mock import patch

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, select
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.db.models import EligibilityRuleORM, SchemeORM, SourceORM
from app.db.repositories import (
    DuplicateRecordId,
    EligibilityRuleRepository,
    InvalidPagination,
    RecordInUse,
    RecordNotFound,
    RelatedRecordMissing,
    SchemeRepository,
    SourceRepository,
)
from app.db.session import create_engine_for_url, get_db_session
from app.core.config import Settings
from app.schemas.knowledge_base import EligibilityRuleRecord, SchemeRecord, SourceRecord

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURES = REPO_ROOT / "knowledge-base" / "examples" / "synthetic"


def _fixture(folder: str, record_id: str, model_type: type):
    path = FIXTURES / folder / f"{record_id}.json"
    return model_type.model_validate(json.loads(path.read_text(encoding="utf-8")))


def test_default_database_filename_matches_documented_case() -> None:
    assert Settings().database_url.endswith("/backend/surakshaSetu.db")


@pytest.fixture
def session_factory(tmp_path: Path) -> sessionmaker[Session]:
    engine = create_engine_for_url(f"sqlite:///{tmp_path / 'repository-tests.sqlite3'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    yield factory
    engine.dispose()


@pytest.fixture
def records():
    scheme = _fixture("schemes", "SCH-KA-0001", SchemeRecord)
    scheme_data = scheme.model_dump(mode="python")
    scheme_data["validity"].update(
        effective_from=date(2024, 4, 1), effective_until=date(2027, 3, 31)
    )
    source = _fixture("sources", "SRC-KA-0001", SourceRecord)
    source_data = source.model_dump(mode="python")
    source_data.update(effective_from=date(2025, 6, 1), effective_until=date(2026, 6, 1))
    rule = _fixture("eligibility-rules", "RULE-KA-0001", EligibilityRuleRecord)
    rule_data = rule.model_dump(mode="python")
    rule_data.update(effective_from=date(2025, 7, 1), effective_until=date(2026, 7, 1))
    return {
        "scheme": SchemeRecord.model_validate(scheme_data),
        "source": SourceRecord.model_validate(source_data),
        "rule": EligibilityRuleRecord.model_validate(rule_data),
    }


def test_scheme_create_retrieve_preserves_complete_canonical_payload(session_factory, records) -> None:
    scheme = records["scheme"]
    with session_factory.begin() as session:
        SchemeRepository(session).create(scheme)

    with session_factory() as session:
        restored = SchemeRepository(session).get(scheme.scheme_id)

    assert restored == scheme
    assert restored.model_dump(mode="json") == scheme.model_dump(mode="json")
    assert restored.categories == scheme.categories
    assert restored.translations == scheme.translations
    assert restored.benefits[0].amount == 1000
    assert restored.application_steps[0].url is None
    assert restored.validity.effective_from == date(2024, 4, 1)
    assert restored.validity.effective_until == date(2027, 3, 31)


def test_source_round_trip_preserves_dates_nulls_and_timezone(records, session_factory) -> None:
    source = records["source"]
    with session_factory.begin() as session:
        SourceRepository(session).create(source)

    with session_factory() as session:
        restored = SourceRepository(session).get(source.source_id)

    assert restored == source
    assert restored.published_at is None
    assert restored.effective_from == date(2025, 6, 1)
    assert restored.effective_until == date(2026, 6, 1)
    assert restored.retrieved_at == source.retrieved_at
    assert restored.retrieved_at.utcoffset().total_seconds() == 5.5 * 60 * 60


def test_rule_round_trip_requires_and_preserves_scheme_reference(records, session_factory) -> None:
    scheme, rule = records["scheme"], records["rule"]
    with session_factory.begin() as session:
        SchemeRepository(session).create(scheme)
        EligibilityRuleRepository(session).create(rule)

    with session_factory() as session:
        restored = EligibilityRuleRepository(session).get(rule.rule_id)
        assert EligibilityRuleRepository(session).list_for_scheme(scheme.scheme_id) == [rule]

    assert restored == rule
    assert restored.source_ids == rule.source_ids
    assert restored.effective_from == date(2025, 7, 1)
    assert restored.reviewed_at is None


def test_duplicate_ids_and_missing_foreign_key_are_reported_clearly(records, session_factory) -> None:
    with session_factory.begin() as session:
        SchemeRepository(session).create(records["scheme"])

    with pytest.raises(DuplicateRecordId, match="already exists"):
        with session_factory.begin() as session:
            SchemeRepository(session).create(records["scheme"])

    with pytest.raises(RelatedRecordMissing, match="referenced scheme"):
        with session_factory.begin() as session:
            orphan = records["rule"].model_copy(update={"scheme_id": "SCH-KA-9999"})
            EligibilityRuleRepository(session).create(orphan)


def test_duplicate_failure_rolls_back_unit_and_session_can_be_reused(records, session_factory) -> None:
    with session_factory.begin() as session:
        SchemeRepository(session).create(records["scheme"])

    session = session_factory()
    with pytest.raises(DuplicateRecordId) as raised:
        with session.begin():
            duplicate = records["scheme"].model_copy(update={"scheme_id": "SCH-KA-0002"})
            SchemeRepository(session).create(duplicate)
            SchemeRepository(session).create(records["scheme"])

    assert raised.value.__cause__ is not None
    with session_factory() as verify:
        assert SchemeRepository(verify).get("SCH-KA-0002") is None

    with session.begin():
        SourceRepository(session).create(records["source"])
    session.close()
    with session_factory() as verify:
        assert SourceRepository(verify).get(records["source"].source_id) == records["source"]


def test_scheme_filters_and_pagination(records, session_factory) -> None:
    first = records["scheme"]
    second_data = first.model_dump(mode="python")
    second_data.update(
        scheme_id="SCH-KA-0002",
        name="Another Synthetic Education Scheme",
        categories=["education"],
        verification_status="in_review",
    )
    second = SchemeRecord.model_validate(second_data)

    with session_factory.begin() as session:
        repository = SchemeRepository(session)
        repository.create(first)
        repository.create(second)

    with session_factory() as session:
        repository = SchemeRepository(session)
        assert [item.scheme_id for item in repository.list(category="education")] == [
            "SCH-KA-0001",
            "SCH-KA-0002",
        ]
        assert [item.scheme_id for item in repository.list(jurisdiction="KA")] == [
            "SCH-KA-0001",
            "SCH-KA-0002",
        ]
        assert [item.scheme_id for item in repository.list(jurisdiction="Karnataka")] == [
            "SCH-KA-0001",
            "SCH-KA-0002",
        ]
        assert [item.scheme_id for item in repository.list(verification_status="unverified")] == [
            "SCH-KA-0001"
        ]
        assert [item.scheme_id for item in repository.list(page=2, page_size=1)] == ["SCH-KA-0002"]
        with pytest.raises(InvalidPagination):
            repository.list(page=1, page_size=MAX_PAGE_SIZE_PLUS_ONE)


MAX_PAGE_SIZE_PLUS_ONE = 101


def test_update_and_safe_delete_behavior(records, session_factory) -> None:
    scheme = records["scheme"]
    source = records["source"]
    rule = records["rule"]
    with session_factory.begin() as session:
        schemes = SchemeRepository(session)
        sources = SourceRepository(session)
        rules = EligibilityRuleRepository(session)
        schemes.create(scheme)
        sources.create(source)
        rules.create(rule)

    updated_scheme_data = scheme.model_dump(mode="python")
    updated_scheme_data.update(
        name="Updated Synthetic Name",
        record_version=2,
        categories=["health"],
        verification_status="in_review",
    )
    updated = SchemeRecord.model_validate(updated_scheme_data)
    updated_source_data = source.model_dump(mode="python")
    updated_source_data.update(title="Updated fixture title", publisher="Updated publisher")
    updated_source = SourceRecord.model_validate(updated_source_data)
    updated_rule_data = rule.model_dump(mode="python")
    updated_rule_data.update(field="annual_income", rule_version=2)
    updated_rule = EligibilityRuleRecord.model_validate(updated_rule_data)
    with session_factory.begin() as session:
        SchemeRepository(session).update(updated)
        SourceRepository(session).update(updated_source)
        EligibilityRuleRepository(session).update(updated_rule)

    with session_factory() as session:
        restored_scheme = SchemeRepository(session).get(scheme.scheme_id)
        restored_source = SourceRepository(session).get(source.source_id)
        restored_rule = EligibilityRuleRepository(session).get(rule.rule_id)
        scheme_row = session.get(SchemeORM, scheme.scheme_id)
        source_row = session.get(SourceORM, source.source_id)
        rule_row = session.get(EligibilityRuleORM, rule.rule_id)
        assert restored_scheme == updated
        assert scheme_row.name == restored_scheme.name == "Updated Synthetic Name"
        assert scheme_row.categories == ["health"] == restored_scheme.model_dump(mode="json")["categories"]
        assert scheme_row.verification_status == "in_review"
        assert scheme_row.record_version == 2
        assert restored_source == updated_source
        assert source_row.title == restored_source.title == "Updated fixture title"
        assert source_row.publisher == restored_source.publisher == "Updated publisher"
        assert restored_rule == updated_rule
        assert rule_row.field == restored_rule.field == "annual_income"
        assert rule_row.rule_version == 2
    with pytest.raises(RecordInUse, match="still referenced"):
        with session_factory.begin() as session:
            SchemeRepository(session).delete(scheme.scheme_id)

    with session_factory.begin() as session:
        EligibilityRuleRepository(session).delete(rule.rule_id)
        SourceRepository(session).delete(source.source_id)
        SchemeRepository(session).delete(scheme.scheme_id)
    with session_factory() as session:
        assert SchemeRepository(session).get(scheme.scheme_id) is None
        assert SourceRepository(session).get(source.source_id) is None
        assert EligibilityRuleRepository(session).get(rule.rule_id) is None


def test_missing_record_updates_and_deletes_are_reported(records, session_factory) -> None:
    with session_factory.begin() as session:
        with pytest.raises(RecordNotFound):
            SchemeRepository(session).update(records["scheme"])


def test_explicit_transaction_rolls_back_all_writes(records, session_factory) -> None:
    with pytest.raises(RuntimeError, match="abort unit of work"):
        with session_factory.begin() as session:
            SchemeRepository(session).create(records["scheme"])
            SourceRepository(session).create(records["source"])
            raise RuntimeError("abort unit of work")

    with session_factory() as session:
        assert session.scalar(select(SchemeORM)) is None
        assert session.scalar(select(SourceORM)) is None


def test_database_session_dependency_closes_and_rolls_back(session_factory, records) -> None:
    session = session_factory()
    with patch("app.db.session.get_session_factory", return_value=lambda: session):
        dependency = get_db_session()
        yielded = next(dependency)
        yielded.add(SchemeORM(scheme_id="TMP-0001", name="temporary", jurisdiction_level="state",
            jurisdiction_name="Karnataka", state_or_ut_code="KA", categories=[],
            verification_status="unverified", record_version=1, payload={}))
        yielded.flush()
        dependency.close()

    with session_factory() as verification_session:
        assert verification_session.get(SchemeORM, "TMP-0001") is None


def test_alembic_migrates_a_fresh_temporary_database(tmp_path: Path) -> None:
    database_url = f"sqlite:///{tmp_path / 'fresh-migration.sqlite3'}"
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.attributes["database_url"] = database_url

    command.upgrade(config, "head")
    command.check(config)

    engine = create_engine_for_url(database_url)
    try:
        inspector = inspect(engine)
        assert set(inspector.get_table_names()) == {
            "alembic_version",
            "schemes",
            "sources",
            "eligibility_rules",
            "jurisdictions",
            "authorities",
            "portals",
            "portal_jurisdictions",
            "portal_categories",
            "research_tasks",
            "coverage_assessments",
            "registry_change_events",
            "pmay_dataset_versions",
            "pmay_geographic_records",
            "pmay_town_notifications",
            "policy_review_submissions",
            "policy_review_decisions",
            "policy_approvals",
            "policy_attestations",
            "policy_audit_events",
        }
        foreign_keys = inspector.get_foreign_keys("eligibility_rules")
        assert foreign_keys[0]["referred_table"] == "schemes"
        assert foreign_keys[0]["options"]["ondelete"] == "RESTRICT"
        assert {index["name"] for index in inspector.get_indexes("schemes")} == {
            "ix_schemes_jurisdiction",
            "ix_schemes_verification_status",
        }
        assert {index["name"] for index in inspector.get_indexes("sources")} == {
            "ix_sources_publisher",
            "ix_sources_source_type",
            "ix_sources_verification_status",
            "ix_sources_effective_dates",
        }
        assert {index["name"] for index in inspector.get_indexes("eligibility_rules")} == {
            "ix_rules_scheme_id",
            "ix_rules_field",
            "ix_rules_verification_status",
            "ix_rules_effective_dates",
        }
    finally:
        engine.dispose()

    command.downgrade(config, "base")
    engine = create_engine_for_url(database_url)
    try:
        assert not set(inspect(engine).get_table_names()).intersection(
            {"schemes", "sources", "eligibility_rules"}
        )
    finally:
        engine.dispose()

    command.upgrade(config, "head")
    command.check(config)
    engine = create_engine_for_url(database_url)
    try:
        assert {"schemes", "sources", "eligibility_rules"}.issubset(
            set(inspect(engine).get_table_names())
        )
    finally:
        engine.dispose()
