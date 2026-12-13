"""Focused tests for the internal nationwide registry foundation."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from pydantic import ValidationError
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.db.models import EligibilityRuleORM, SchemeORM, SourceORM
from app.db.repositories import EligibilityRuleRepository, SchemeRepository, SourceRepository
from app.db.registry_models import (
    AuthorityORM,
    CoverageAssessmentORM,
    JurisdictionORM,
    PortalCategoryORM,
    PortalJurisdictionORM,
    PortalORM,
    RegistryChangeEventORM,
    ResearchTaskORM,
)
from app.db.registry_repositories import RegistryConflict, RegistryRepository
from app.db.session import create_engine_for_url
from app.schemas.knowledge_base import Category, JurisdictionLevel
from app.schemas.registry.models import (
    AssessmentMethod,
    AuditAction,
    AuthorityCreate,
    AuthorityType,
    AvailabilityStatus,
    CoverageAssessmentCreate,
    CoverageStatus,
    ExternalJurisdictionIdentifier,
    JurisdictionAlias,
    JurisdictionCreate,
    OfficialDomainStatus,
    PortalCategoryCreate,
    PortalCreate,
    PortalJurisdictionCreate,
    PortalType,
    RegistryChangeEvent,
    ResearchOutcome,
    ResearchTaskCreate,
    ResearchTaskStatus,
    ResearchTaskTransition,
    ResearchTaskType,
    normalize_jurisdiction_name,
)
from app.services.registry_service import (
    RegistryService,
    RegistryValidationError,
    check_jurisdiction_seed,
    load_jurisdiction_reference_data,
    seed_jurisdictions,
)

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPOSITORY_ROOT / "backend"
DATA_PATH = REPOSITORY_ROOT / "knowledge-base/reference/jurisdictions.json"
NOW = datetime(2026, 12, 11, 8, 0, tzinfo=timezone.utc)


@pytest.fixture
def session_factory(tmp_path: Path) -> sessionmaker[Session]:
    engine = create_engine_for_url(f"sqlite:///{tmp_path / 'registry.sqlite3'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    yield factory
    engine.dispose()


def _seed(session: Session) -> None:
    _meta, records = load_jurisdiction_reference_data(DATA_PATH)
    seed_jurisdictions(session, records, actor_id="test-operator")


def _portal(portal_id: str, *, url: str = "https://service.gov.in", authority_id: str | None = None) -> PortalCreate:
    return PortalCreate(
        portal_id=portal_id,
        portal_name=f"Test portal {portal_id}",
        canonical_base_url=url,
        official_domain="service.gov.in",
        portal_type=PortalType.GOVERNMENT_SERVICE,
        responsible_authority_id=authority_id,
    )


def test_reference_roster_has_expected_coverage_and_provenance() -> None:
    metadata, records = load_jurisdiction_reference_data(DATA_PATH)
    assert len(records) == 37
    assert sum(row.level is JurisdictionLevel.CENTRAL for row in records) == 1
    assert sum(row.level is JurisdictionLevel.STATE for row in records) == 28
    assert sum(row.level is JurisdictionLevel.UNION_TERRITORY for row in records) == 8
    assert len({row.jurisdiction_id for row in records}) == 37
    codes = [row.external_code for row in records if row.external_code]
    assert len(codes) == len(set(codes)) == 36
    central = next(row for row in records if row.level is JurisdictionLevel.CENTRAL)
    assert central.external_code_system is central.external_code is None
    assert metadata.code_system == "LGD"
    assert metadata.retrieved_at.isoformat().startswith("2026-12-11")
    assert "https://data.gov.in/resource/local-government-directory-lgd-states" in metadata.sources
    assert {"State LGD Code", "State Name (In English)", "State or UT"}.issubset(metadata.field_names)
    expected_codes = {
        "Andaman and Nicobar Islands": "35", "Andhra Pradesh": "28", "Arunachal Pradesh": "12",
        "Assam": "18", "Bihar": "10", "Chandigarh": "4", "Chhattisgarh": "22",
        "Goa": "30", "Gujarat": "24", "Haryana": "6", "Himachal Pradesh": "2", "Jammu and Kashmir": "1",
        "Jharkhand": "20", "Karnataka": "29", "Kerala": "32", "Ladakh": "37", "Lakshadweep": "31",
        "Madhya Pradesh": "23", "Maharashtra": "27", "Manipur": "14", "Meghalaya": "17", "Mizoram": "15",
        "Nagaland": "13", "Odisha": "21", "Puducherry": "34", "Punjab": "3", "Rajasthan": "8",
        "Sikkim": "11", "Tamil Nadu": "33", "Telangana": "36",
        "Dadra and Nagar Haveli and Daman and Diu": "38", "Delhi": "7", "Tripura": "16", "Uttarakhand": "5",
        "Uttar Pradesh": "9", "West Bengal": "19",
    }
    assert {row.canonical_name: row.external_code for row in records if row.external_code} == expected_codes
    delhi = next(row for row in records if row.jurisdiction_id == "ut-delhi")
    assert delhi.canonical_name == "Delhi"
    assert delhi.external_code == "7"
    assert [(alias.name, alias.source_url) for alias in delhi.aliases] == [(
        "NCT of Delhi", "https://www.mha.gov.in/index.php/union-territories-division",
    )]


def test_jurisdiction_resolves_canonical_name_id_and_reviewed_alias(session_factory) -> None:
    with session_factory.begin() as session:
        _seed(session)
        repository = RegistryRepository(session)
        by_id = repository.resolve_jurisdiction("ut-delhi")
        by_name = repository.resolve_jurisdiction("  dELhi  ")
        by_alias = RegistryService(session).resolve_jurisdiction(" nct   of   DELHI ")
        assert by_id is not None and by_name is not None and by_alias is not None
        assert by_id.jurisdiction_id == by_name.jurisdiction_id == by_alias.jurisdiction_id == "ut-delhi"


def test_alias_addition_normalizes_unicode_preserves_provenance_and_audits(session_factory) -> None:
    with session_factory.begin() as session:
        _seed(session)
        service = RegistryService(session)
        record = JurisdictionCreate(
            jurisdiction_id="state-unicode-test", level=JurisdictionLevel.STATE,
            canonical_name="Café Region", external_code_system="TEST", external_code="cafe-1",
            reference_source_url="https://example.gov/reference",
            reference_retrieved_at=NOW,
        )
        service.create_jurisdiction(record, actor_id="operator-1")
        alias = JurisdictionAlias(
            name="Café State", source_url="https://example.gov/names", reviewed_at=NOW,
        )
        updated = service.add_jurisdiction_alias("state-unicode-test", alias, actor_id="operator-1")
        assert updated.aliases[-1] == alias.model_dump(mode="json")
        assert service.resolve_jurisdiction("  CAFE\u0301   STATE ").jurisdiction_id == "state-unicode-test"
        events = list(session.scalars(select(RegistryChangeEventORM).where(
            RegistryChangeEventORM.jurisdiction_id == "state-unicode-test",
        )))
        event = next((item for item in events if (
            item.action == AuditAction.UPDATED.value and "aliases" in item.changed_fields
        )), None)
        assert event is not None
        assert event.evidence_references == ["https://example.gov/names"]


def test_jurisdiction_name_collisions_and_missing_alias_evidence_are_rejected(session_factory) -> None:
    with pytest.raises(ValidationError):
        JurisdictionAlias(name="Unsupported alias")

    with session_factory.begin() as session:
        _seed(session)
        service = RegistryService(session)
        original_aliases = list(session.get(JurisdictionORM, "ut-delhi").aliases)
        original_event_count = len(list(session.scalars(select(RegistryChangeEventORM))))
        with pytest.raises(RegistryConflict, match="conflicts"):
            service.add_jurisdiction_alias(
                "ut-delhi",
                JurisdictionAlias(name="  KARNATAKA ", source_url="https://example.gov/evidence", reviewed_at=NOW),
                actor_id="operator-1",
            )
        with pytest.raises(RegistryValidationError, match="duplicates"):
            service.add_jurisdiction_alias(
                "ut-delhi",
                JurisdictionAlias(name="delhi", source_url="https://example.gov/evidence", reviewed_at=NOW),
                actor_id="operator-1",
            )
        with pytest.raises(RegistryConflict, match="already belongs"):
            service.create_jurisdiction(JurisdictionCreate(
                jurisdiction_id="state-karnataka-copy", level=JurisdictionLevel.STATE,
                canonical_name="  kArNaTaKa  ", external_code_system="TEST", external_code="copy-1",
                reference_source_url="https://example.gov/reference", reference_retrieved_at=NOW,
            ), actor_id="operator-1")

    with session_factory() as session:
        delhi = session.get(JurisdictionORM, "ut-delhi")
        assert delhi.aliases == original_aliases
        assert session.get(JurisdictionORM, "state-karnataka-copy") is None
        events = list(session.scalars(select(RegistryChangeEventORM).where(
            RegistryChangeEventORM.jurisdiction_id == "ut-delhi",
        )))
        assert len(list(session.scalars(select(RegistryChangeEventORM)))) == original_event_count
        assert not any(
            item.action == AuditAction.UPDATED.value and "aliases" in item.changed_fields
            for item in events
        )


def test_ambiguous_legacy_names_raise_instead_of_selecting_first(session_factory) -> None:
    with session_factory.begin() as session:
        _seed(session)
        session.add(JurisdictionORM(
            jurisdiction_id="legacy-karnataka-duplicate", level="state", canonical_name=" KARNATAKA ",
            external_code_system="TEST", external_code="legacy-1", is_active=True, aliases=[],
            reference_source_url="https://example.gov/reference", reference_retrieved_at=NOW,
        ))
    with session_factory() as session:
        with pytest.raises(RegistryConflict, match="ambiguous"):
            RegistryRepository(session).resolve_jurisdiction("Karnataka")


@pytest.mark.parametrize("document", [[], {"metadata": {}, "jurisdictions": []}])
def test_reference_loader_rejects_non_object_and_empty_rosters(tmp_path: Path, document) -> None:
    path = tmp_path / "invalid-jurisdictions.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(RegistryValidationError, match="JSON object|missing metadata or records"):
        load_jurisdiction_reference_data(path)


def test_seed_is_idempotent_and_does_not_overwrite_reviewer_metadata(session_factory) -> None:
    _metadata, records = load_jurisdiction_reference_data(DATA_PATH)
    with session_factory.begin() as session:
        assert seed_jurisdictions(session, records, actor_id="test-operator") == 37
    with session_factory.begin() as session:
        central = session.get(JurisdictionORM, "central-government")
        central.canonical_name = "Locally reviewed label"
        central.is_active = False
        central.aliases = [{"name": "Reviewed alias", "source_url": "https://example.org/evidence", "reviewed_at": NOW.isoformat()}]
    with session_factory.begin() as session:
        assert seed_jurisdictions(session, records, actor_id="test-operator") == 0
    with session_factory() as session:
        central = session.get(JurisdictionORM, "central-government")
        assert central.canonical_name == "Locally reviewed label"
        assert central.is_active is False
        assert central.aliases[0]["name"] == "Reviewed alias"
        assert len(list(session.scalars(select(RegistryChangeEventORM)))) == 37


def test_seed_check_detects_code_conflict_without_writing(session_factory) -> None:
    _metadata, records = load_jurisdiction_reference_data(DATA_PATH)
    with session_factory.begin() as session:
        seed_jurisdictions(session, [records[1]], actor_id="test-operator")
        duplicate_code = records[1].model_copy(update={
            "jurisdiction_id": "state-test-conflict",
            "canonical_name": "Distinct Test State Name",
        })
        with pytest.raises(RegistryConflict, match="external jurisdiction code"):
            seed_jurisdictions(session, [duplicate_code], actor_id="test-operator")
    with session_factory() as session:
        assert session.get(JurisdictionORM, "state-test-conflict") is None


def test_seed_apply_late_conflict_rolls_back_all_rows_and_events(session_factory) -> None:
    _metadata, records = load_jurisdiction_reference_data(DATA_PATH)
    conflicting_payload = records[1].model_dump(mode="python")
    conflicting_payload.update(jurisdiction_id="state-late-conflict", external_code="99")
    conflicting = JurisdictionCreate.model_validate(conflicting_payload)
    with session_factory.begin() as session:
        session.add(JurisdictionORM(
            jurisdiction_id="state-existing-code", level="state", canonical_name="Existing Custom State",
            external_code_system="LGD", external_code="99", is_active=False, aliases=[],
            reference_source_url="https://example.gov/existing", reference_retrieved_at=NOW,
        ))

    with pytest.raises(RegistryConflict, match="already assigned"):
        with session_factory.begin() as session:
            # Central would be inserted first; the later LGD conflict must abort the whole unit.
            seed_jurisdictions(session, [records[0], conflicting], actor_id="test-operator")

    with session_factory() as session:
        assert session.get(JurisdictionORM, "central-government") is None
        existing = session.get(JurisdictionORM, "state-existing-code")
        assert existing.canonical_name == "Existing Custom State"
        assert existing.external_code == "99" and existing.is_active is False
        assert session.get(JurisdictionORM, "state-late-conflict") is None
        assert list(session.scalars(select(RegistryChangeEventORM))) == []


def test_seed_check_is_read_only(session_factory) -> None:
    _metadata, records = load_jurisdiction_reference_data(DATA_PATH)
    with session_factory() as session:
        check_jurisdiction_seed(session, records)
        assert session.scalar(select(JurisdictionORM)) is None
    with session_factory() as session:
        assert session.scalar(select(RegistryChangeEventORM)) is None


def test_seed_cli_default_check_and_explicit_apply_use_only_a_temp_database(tmp_path: Path) -> None:
    db_path = tmp_path / "seed-cli.sqlite3"
    database_url = f"sqlite:///{db_path}"
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.attributes["database_url"] = database_url
    command.upgrade(config, "head")
    environment = os.environ.copy()
    environment["DATABASE_URL"] = database_url
    check = subprocess.run(
        [sys.executable, "-m", "app.cli.seed_jurisdictions"],
        cwd=BACKEND_DIR, env=environment, capture_output=True, text=True, check=False,
    )
    assert check.returncode == 0
    assert "no database changes made" in check.stdout
    engine = create_engine_for_url(database_url)
    with sessionmaker(bind=engine)() as session:
        assert session.scalar(select(JurisdictionORM)) is None
    engine.dispose()

    apply = subprocess.run(
        [sys.executable, "-m", "app.cli.seed_jurisdictions", "--apply"],
        cwd=BACKEND_DIR, env=environment, capture_output=True, text=True, check=False,
    )
    assert apply.returncode == 0
    assert "37 inserted" in apply.stdout
    engine = create_engine_for_url(database_url)
    with sessionmaker(bind=engine)() as session:
        assert len(list(session.scalars(select(JurisdictionORM)))) == 37
    engine.dispose()


def test_seed_cli_does_not_create_missing_sqlite_database(tmp_path: Path) -> None:
    db_path = tmp_path / "must-not-be-created.sqlite3"
    environment = os.environ.copy()
    environment["DATABASE_URL"] = f"sqlite:///{db_path}"
    result = subprocess.run(
        [sys.executable, "-m", "app.cli.seed_jurisdictions", "--check"],
        cwd=BACKEND_DIR, env=environment, capture_output=True, text=True, check=False,
    )
    assert result.returncode == 1
    assert "does not exist" in result.stderr
    assert not db_path.exists()
def test_jurisdiction_contract_rejects_unknown_level_and_unpaired_codes(session_factory) -> None:
    _metadata, records = load_jurisdiction_reference_data(DATA_PATH)
    state = records[1].model_dump(mode="python")
    state["level"] = "made_up"
    from app.schemas.registry.models import JurisdictionCreate

    with pytest.raises(ValidationError):
        JurisdictionCreate.model_validate(state)
    assert ExternalJurisdictionIdentifier(code_system="LGD", code="28").code == "28"
    state = records[1].model_dump(mode="python")
    state["external_code"] = None
    with pytest.raises(ValidationError):
        JurisdictionCreate.model_validate(state)


def test_duplicate_external_codes_are_rejected_by_database(session_factory) -> None:
    _metadata, records = load_jurisdiction_reference_data(DATA_PATH)
    duplicate = records[1].model_copy(update={"jurisdiction_id": "state-duplicate-code"})
    with session_factory.begin() as session:
        RegistryRepository(session).create_jurisdiction(records[1])
    with pytest.raises(RegistryConflict):
        with session_factory.begin() as session:
            RegistryRepository(session).create_jurisdiction(duplicate)


def test_database_enforces_numeric_lgd_codes_without_restricting_other_systems(session_factory) -> None:
    insert_statement = text(
        "INSERT INTO jurisdictions (jurisdiction_id, level, canonical_name, external_code_system, external_code, "
        "is_active, aliases, reference_source_url, reference_retrieved_at) "
        "VALUES (:id, 'state', :name, :system, :code, 1, '[]', 'https://example.gov/reference', :retrieved_at)"
    )
    params = {"retrieved_at": NOW.isoformat()}
    with session_factory.begin() as session:
        session.execute(insert_statement, {
            **params, "id": "state-valid-lgd-direct", "name": "Valid LGD State", "system": "LGD", "code": "902",
        })
        session.execute(insert_statement, {
            **params, "id": "state-other-code-system", "name": "Other Code State", "system": "TEST", "code": "A-9",
        })
    for index, invalid_code in enumerate(["", "letters", "12x", None]):
        with pytest.raises(IntegrityError):
            with session_factory.begin() as session:
                session.execute(insert_statement, {
                    **params, "id": f"state-invalid-lgd-{index}", "name": f"Invalid LGD {index}",
                    "system": "LGD", "code": invalid_code,
                })
    with session_factory() as session:
        assert session.get(JurisdictionORM, "state-valid-lgd-direct").external_code == "902"
        assert session.get(JurisdictionORM, "state-other-code-system").external_code == "A-9"


def test_migrated_database_enforces_research_task_status_metadata_matrix(tmp_path: Path) -> None:
    database_url = f"sqlite:///{tmp_path / 'task-lifecycle-migration.sqlite3'}"
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.attributes["database_url"] = database_url
    command.upgrade(config, "head")
    engine = create_engine_for_url(database_url)
    insert_task = text(
        "INSERT INTO research_tasks (task_id, jurisdiction_id, task_type, status, priority, created_by, "
        "evidence_references, blocked_reason, cancelled_reason, completed_at, completion_outcome, "
        "completion_notes, completion_method) VALUES (:task_id, 'state-fixture', 'follow_up', :status, "
        "'normal', 'operator-test', :evidence_references, :blocked_reason, :cancelled_reason, :completed_at, "
        ":completion_outcome, :completion_notes, :completion_method)"
    )

    def task_values(task_id: str, status: str, **overrides: str) -> dict[str, str | None]:
        return {
            "task_id": task_id,
            "status": status,
            "evidence_references": "[]",
            "blocked_reason": None,
            "cancelled_reason": None,
            "completed_at": None,
            "completion_outcome": None,
            "completion_notes": None,
            "completion_method": None,
            **overrides,
        }

    try:
        with engine.begin() as connection:
            connection.execute(text(
                "INSERT INTO jurisdictions (jurisdiction_id, level, canonical_name, is_active, aliases, "
                "reference_source_url, reference_retrieved_at) VALUES "
                "('state-fixture', 'state', 'Fixture State', 1, '[]', 'https://example.gov', :retrieved_at)"
            ), {"retrieved_at": NOW.isoformat()})

        migrated_checks = {
            constraint["name"]
            for constraint in inspect(engine).get_check_constraints("research_tasks")
        }
        assert {
            "ck_research_tasks_blocked_reason_only_when_blocked",
            "ck_research_tasks_cancelled_reason_only_when_cancelled",
            "ck_research_tasks_completion_metadata_only_when_completed",
        }.issubset(migrated_checks)
        with engine.connect() as connection:
            trigger_rows = connection.execute(text(
                "SELECT name, sql FROM sqlite_master WHERE type='trigger' AND tbl_name='research_tasks'"
            )).all()
        trigger_sql = dict(trigger_rows)
        assert {
            "trg_research_tasks_evidence_valid_insert",
            "trg_research_tasks_evidence_valid_update",
        }.issubset(trigger_sql)
        for name in (
            "trg_research_tasks_evidence_valid_insert",
            "trg_research_tasks_evidence_valid_update",
        ):
            definition = trigger_sql[name]
            assert definition.index("json_valid") < definition.index("json_type") < definition.index("json_each")
            assert "RAISE(ABORT, 'research task evidence_references must be strict JSON')" in definition

        valid = [
            task_values("task-valid-open", "open"),
            task_values("task-valid-blocked", "blocked", blocked_reason="Waiting for evidence"),
            task_values("task-valid-cancelled", "cancelled", cancelled_reason="Scope withdrawn"),
            task_values(
                "task-valid-completed", "completed",
                evidence_references='["https://example.gov/evidence"]',
                completed_at=NOW.isoformat(), completion_outcome="no_candidates_found",
                completion_notes="Review completed.", completion_method="Manual review",
            ),
        ]
        for values in valid:
            with engine.begin() as connection:
                connection.execute(insert_task, values)

        valid_completed = task_values(
            "template-completed", "completed",
            evidence_references='["https://example.gov/evidence"]',
            completed_at=NOW.isoformat(), completion_outcome="no_candidates_found",
            completion_notes="Review completed.", completion_method="Manual review",
        )

        def completed_task_values(task_id: str, **overrides: str | None) -> dict[str, str | None]:
            values = {key: value for key, value in valid_completed.items() if key not in {"task_id", "status"}}
            values.update(overrides)
            return task_values(task_id, "completed", **values)

        invalid = [
            task_values("task-invalid-stale-block", "in_progress", blocked_reason="stale"),
            task_values("task-invalid-stale-cancel", "open", cancelled_reason="stale"),
            task_values("task-invalid-empty-block", "blocked", blocked_reason=""),
            task_values("task-invalid-empty-cancel", "cancelled", cancelled_reason=""),
            task_values("task-invalid-date", "open", completed_at=NOW.isoformat()),
            task_values("task-invalid-outcome", "open", completion_outcome="no_candidates_found"),
            task_values("task-invalid-notes", "open", completion_notes="stale"),
            task_values("task-invalid-method", "open", completion_method="Manual review"),
            task_values("task-invalid-evidence", "open", evidence_references='["https://example.gov/evidence"]'),
            task_values("task-invalid-blocked-missing", "blocked"),
            task_values("task-invalid-cancelled-missing", "cancelled"),
            task_values("task-invalid-completed-missing", "completed"),
            completed_task_values("task-invalid-completed-empty-evidence", evidence_references="[]"),
            completed_task_values("task-invalid-empty-item", evidence_references='[""]'),
            completed_task_values("task-invalid-number-item", evidence_references="[1]"),
            completed_task_values(
                "task-invalid-json5-trailing-comma",
                evidence_references='["https://example.gov/evidence",]',
            ),
            completed_task_values(
                "task-invalid-json5-single-quote",
                evidence_references="['https://example.gov/evidence']",
            ),
            completed_task_values(
                "task-invalid-json5-unquoted-key",
                evidence_references="[{evidence:'https://example.gov/evidence'}]",
            ),
            completed_task_values("task-invalid-malformed-json", evidence_references='["unterminated]'),
            task_values("task-invalid-object-evidence", "open", evidence_references='{"evidence":"text"}'),
        ]
        for field in ("completed_at", "completion_outcome", "completion_notes", "completion_method"):
            invalid.append(completed_task_values(f"task-invalid-missing-{field}", **{field: None}))
        for values in (
            completed_task_values("task-invalid-empty-completion-notes", completion_notes=""),
            completed_task_values("task-invalid-empty-completion-method", completion_method=""),
        ):
            invalid.append(values)
        for values in invalid:
            evidence_trigger_failure = values["task_id"] in {
                "task-invalid-empty-item", "task-invalid-number-item", "task-invalid-object-evidence",
            }
            strict_json_failure = values["task_id"] in {
                "task-invalid-json5-trailing-comma", "task-invalid-json5-single-quote",
                "task-invalid-json5-unquoted-key", "task-invalid-malformed-json",
            }
            expected_error = (
                "research task evidence_references must be strict JSON" if strict_json_failure
                else "research task evidence_references must be an array of nonempty strings" if evidence_trigger_failure
                else None
            )
            error_context = (
                pytest.raises(IntegrityError, match=expected_error)
                if expected_error is not None
                else pytest.raises(IntegrityError)
            )
            with error_context:
                with engine.begin() as connection:
                    connection.execute(insert_task, values)
            with engine.connect() as connection:
                assert connection.scalar(
                    text("SELECT count(*) FROM research_tasks WHERE task_id=:task_id"),
                    {"task_id": values["task_id"]},
                ) == 0

        with engine.connect() as connection:
            assert connection.scalar(text("SELECT count(*) FROM research_tasks")) == len(valid)

        with engine.begin() as connection:
            connection.execute(insert_task, task_values(
                "task-update-cancelled", "cancelled", cancelled_reason="Original cancellation reason",
            ))
            connection.execute(insert_task, completed_task_values("task-update-completed"))
            connection.execute(insert_task, completed_task_values("task-update-completion-text"))
            connection.execute(insert_task, task_values("task-update-open", "open"))
        update_cases = [
            ("UPDATE research_tasks SET cancelled_reason='' WHERE task_id='task-update-cancelled'", None),
            ("UPDATE research_tasks SET completion_notes='' WHERE task_id='task-update-completion-text'", None),
            ("UPDATE research_tasks SET completion_method='' WHERE task_id='task-update-completion-text'", None),
            ("UPDATE research_tasks SET evidence_references='[\"\"]' WHERE task_id='task-update-completed'", "research task evidence_references must be an array of nonempty strings"),
            ("UPDATE research_tasks SET evidence_references='[\"https://example.gov/evidence\",]' WHERE task_id='task-update-completed'", "research task evidence_references must be strict JSON"),
            ("UPDATE research_tasks SET evidence_references='[''https://example.gov/evidence'']' WHERE task_id='task-update-completed'", "research task evidence_references must be strict JSON"),
            ("UPDATE research_tasks SET evidence_references='[\"unterminated]' WHERE task_id='task-update-completed'", "research task evidence_references must be strict JSON"),
            ("UPDATE research_tasks SET evidence_references='[1]' WHERE task_id='task-update-open'", "research task evidence_references must be an array of nonempty strings"),
            ("UPDATE research_tasks SET blocked_reason='stale' WHERE task_id='task-update-open'", None),
        ]
        for statement, expected_error in update_cases:
            error_context = (
                pytest.raises(IntegrityError, match=expected_error)
                if expected_error is not None
                else pytest.raises(IntegrityError)
            )
            with error_context:
                with engine.begin() as connection:
                    connection.execute(text(statement))
        with engine.connect() as connection:
            assert connection.scalar(text(
                "SELECT cancelled_reason FROM research_tasks WHERE task_id='task-update-cancelled'"
            )) == "Original cancellation reason"
            assert connection.scalar(text(
                "SELECT evidence_references FROM research_tasks WHERE task_id='task-update-completed'"
            )) == '["https://example.gov/evidence"]'
            assert connection.scalar(text(
                "SELECT evidence_references FROM research_tasks WHERE task_id='task-update-open'"
            )) == "[]"
            assert connection.scalar(text(
                "SELECT completion_notes FROM research_tasks WHERE task_id='task-update-completion-text'"
            )) == "Review completed."
            assert connection.scalar(text(
                "SELECT completion_method FROM research_tasks WHERE task_id='task-update-completion-text'"
            )) == "Manual review"
    finally:
        engine.dispose()

    command.downgrade(config, "0001_initial_persistence")
    engine = create_engine_for_url(database_url)
    try:
        with engine.connect() as connection:
            assert not set(connection.execute(text(
                "SELECT name FROM sqlite_master WHERE type='trigger' AND name LIKE 'trg_research_tasks_evidence_valid_%'"
            )).scalars())
    finally:
        engine.dispose()
    command.upgrade(config, "head")
    engine = create_engine_for_url(database_url)
    try:
        reupgraded_checks = {
            constraint["name"]
            for constraint in inspect(engine).get_check_constraints("research_tasks")
        }
        assert {
            "ck_research_tasks_blocked_reason_only_when_blocked",
            "ck_research_tasks_cancelled_reason_only_when_cancelled",
            "ck_research_tasks_completion_metadata_only_when_completed",
        }.issubset(reupgraded_checks)
        with engine.connect() as connection:
            reupgraded_triggers = set(connection.execute(text(
                "SELECT name FROM sqlite_master WHERE type='trigger' AND tbl_name='research_tasks'"
            )).scalars())
        assert {
            "trg_research_tasks_evidence_valid_insert",
            "trg_research_tasks_evidence_valid_update",
        }.issubset(reupgraded_triggers)
        with engine.begin() as connection:
            connection.execute(text(
                "INSERT INTO jurisdictions (jurisdiction_id, level, canonical_name, is_active, aliases, "
                "reference_source_url, reference_retrieved_at) VALUES "
                "('state-fixture', 'state', 'Fixture State', 1, '[]', 'https://example.gov', :retrieved_at)"
            ), {"retrieved_at": NOW.isoformat()})
        with pytest.raises(IntegrityError):
            with engine.begin() as connection:
                connection.execute(insert_task, task_values(
                    "task-reupgraded-invalid", "in_progress", blocked_reason="stale",
                ))
        with pytest.raises(IntegrityError, match="research task evidence_references must be strict JSON"):
            with engine.begin() as connection:
                connection.execute(insert_task, task_values(
                    "task-reupgraded-json5", "completed",
                    evidence_references='["https://example.gov/evidence",]',
                    completed_at=NOW.isoformat(), completion_outcome="no_candidates_found",
                    completion_notes="Review completed.", completion_method="Manual review",
                ))
        with engine.connect() as connection:
            assert connection.scalar(text(
                "SELECT count(*) FROM research_tasks WHERE task_id='task-reupgraded-invalid'"
            )) == 0
    finally:
        engine.dispose()


def test_metadata_created_database_installs_evidence_triggers(session_factory) -> None:
    with session_factory.begin() as session:
        _seed(session)
    engine = session_factory.kw["bind"]
    with engine.connect() as connection:
        trigger_rows = connection.execute(text(
            "SELECT name, sql FROM sqlite_master WHERE type='trigger' AND tbl_name='research_tasks'"
        )).all()
    trigger_sql = dict(trigger_rows)
    assert {
        "trg_research_tasks_evidence_valid_insert",
        "trg_research_tasks_evidence_valid_update",
    }.issubset(trigger_sql)
    for name in (
        "trg_research_tasks_evidence_valid_insert",
        "trg_research_tasks_evidence_valid_update",
    ):
        definition = trigger_sql[name]
        assert definition.index("json_valid") < definition.index("json_type") < definition.index("json_each")
    for task_id, payload in (
        ("metadata-invalid-evidence-empty", '[""]'),
        ("metadata-invalid-evidence-json5", '["https://example.gov/evidence",]'),
        ("metadata-invalid-evidence-single-quote", "['https://example.gov/evidence']"),
        ("metadata-invalid-evidence-malformed", '["unterminated]'),
    ):
        expected_error = (
            "research task evidence_references must be an array of nonempty strings"
            if task_id.endswith("empty")
            else "research task evidence_references must be strict JSON"
        )
        with pytest.raises(IntegrityError, match=expected_error):
            with engine.begin() as connection:
                connection.execute(text(
                    "INSERT INTO research_tasks (task_id, jurisdiction_id, task_type, status, priority, created_by, evidence_references) "
                    "VALUES (:id, 'state-karnataka', 'follow_up', 'open', 'normal', 'operator', :evidence)"
                ), {"id": task_id, "evidence": payload})
    with engine.connect() as connection:
        assert connection.scalar(text(
            "SELECT count(*) FROM research_tasks WHERE task_id LIKE 'metadata-invalid-evidence-%'"
        )) == 0

    completed_insert = text(
        "INSERT INTO research_tasks (task_id, jurisdiction_id, task_type, status, priority, created_by, "
        "evidence_references, completed_at, completion_outcome, completion_notes, completion_method) "
        "VALUES ('metadata-valid-completed', 'state-karnataka', 'follow_up', 'completed', 'normal', 'operator', "
        "'[\"https://example.gov/evidence\"]', :completed_at, 'no_candidates_found', 'Reviewed', 'Manual review')"
    )
    with engine.begin() as connection:
        connection.execute(completed_insert, {"completed_at": NOW.isoformat()})
    for payload, error_text in (
        ('["https://example.gov/evidence",]', "research task evidence_references must be strict JSON"),
        ("['https://example.gov/evidence']", "research task evidence_references must be strict JSON"),
        ('["unterminated]', "research task evidence_references must be strict JSON"),
    ):
        with pytest.raises(IntegrityError, match=error_text):
            with engine.begin() as connection:
                connection.execute(text(
                    "UPDATE research_tasks SET evidence_references=:evidence WHERE task_id='metadata-valid-completed'"
                ), {"evidence": payload})
    with engine.connect() as connection:
        assert connection.scalar(text(
            "SELECT evidence_references FROM research_tasks WHERE task_id='metadata-valid-completed'"
        )) == '["https://example.gov/evidence"]'


def test_authority_hierarchy_and_restrictive_delete(session_factory) -> None:
    with session_factory.begin() as session:
        _seed(session)
        service = RegistryService(session)
        root = AuthorityCreate(
            authority_id="authority-root", official_name="Test department", authority_type=AuthorityType.STATE_DEPARTMENT,
            jurisdiction_id="state-karnataka",
        )
        child = AuthorityCreate(
            authority_id="authority-child", official_name="Test unit", authority_type=AuthorityType.GOVERNMENT_AGENCY,
            jurisdiction_id="state-karnataka", parent_authority_id="authority-root",
        )
        service.create_authority(root, actor_id="operator-1")
        service.create_authority(child, actor_id="operator-1")
        service.create_portal(_portal("portal-owned", authority_id="authority-root"), actor_id="operator-1")

    with pytest.raises(RegistryValidationError, match="Parent authority does not exist"):
        with session_factory.begin() as session:
            RegistryService(session).create_authority(AuthorityCreate(
                authority_id="authority-orphan", official_name="Orphan", authority_type=AuthorityType.GOVERNMENT_AGENCY,
                jurisdiction_id="state-karnataka", parent_authority_id="authority-missing",
            ), actor_id="operator-1")

    with pytest.raises(ValidationError, match="own parent"):
        AuthorityCreate(
            authority_id="authority-self", official_name="Self", authority_type=AuthorityType.STATE_DEPARTMENT,
            jurisdiction_id="state-karnataka", parent_authority_id="authority-self",
        )

    with pytest.raises(RegistryValidationError, match="cycle"):
        with session_factory.begin() as session:
            RegistryService(session).set_authority_parent("authority-root", "authority-child", actor_id="operator-1")

    with pytest.raises(IntegrityError):
        with session_factory.begin() as session:
            session.execute(text(
                "UPDATE authorities SET parent_authority_id='authority-child' WHERE authority_id='authority-root'"
            ))

    with pytest.raises(RegistryConflict):
        with session_factory.begin() as session:
            RegistryRepository(session).delete_authority("authority-root")


@pytest.mark.parametrize("url", [
    "ftp://service.gov.in", "https://user:secret@service.gov.in", "https:///missing-host",
    "https://bad host", "https://service..gov.in", "https://service.gov.in/?query=1",
])
def test_portal_url_validation_rejects_unsafe_or_malformed_urls(url: str) -> None:
    with pytest.raises(ValidationError):
        _portal("portal-invalid", url=url)


def test_portal_defaults_to_unverified_and_unknown_and_normalizes_url(session_factory) -> None:
    portal = _portal("portal-default", url="HTTPS://SERVICE.GOV.IN/")
    assert portal.official_domain_status is OfficialDomainStatus.UNVERIFIED
    assert portal.availability_status is AvailabilityStatus.UNKNOWN
    assert portal.canonical_base_url == "https://service.gov.in"
    assert _portal("portal-default-port", url="https://SERVICE.GOV.IN:443/").canonical_base_url == portal.canonical_base_url
    with session_factory.begin() as session:
        _seed(session)
        service = RegistryService(session)
        service.create_portal(portal, actor_id="operator-1")
        service.create_portal(_portal("portal-second", url="https://other.gov.in"), actor_id="operator-1")
        service.add_portal_jurisdiction(PortalJurisdictionCreate(
            portal_id="portal-default", jurisdiction_id="state-karnataka", scope_notes="test scope",
        ), actor_id="operator-1")
        service.add_portal_jurisdiction(PortalJurisdictionCreate(
            portal_id="portal-default", jurisdiction_id="state-kerala",
        ), actor_id="operator-1")
        service.add_portal_jurisdiction(PortalJurisdictionCreate(
            portal_id="portal-second", jurisdiction_id="state-karnataka",
        ), actor_id="operator-1")
        service.add_portal_category(PortalCategoryCreate(portal_id="portal-default", category=Category.HEALTH), actor_id="operator-1")
        service.add_portal_category(PortalCategoryCreate(portal_id="portal-default", category=Category.EDUCATION), actor_id="operator-1")
        service.add_portal_category(PortalCategoryCreate(portal_id="portal-second", category=Category.HEALTH), actor_id="operator-1")
        assert len(RegistryRepository(session).list_portal_jurisdictions("portal-default")) == 2
        assert len(RegistryRepository(session).list_portal_categories("portal-default")) == 2
    with pytest.raises(RegistryConflict):
        with session_factory.begin() as session:
            RegistryRepository(session).create_portal(_portal("portal-duplicate", url="https://service.gov.in/"))


def test_portal_domain_review_requires_human_evidence_and_never_implies_availability(session_factory) -> None:
    with session_factory.begin() as session:
        _seed(session)
        service = RegistryService(session)
        service.create_portal(_portal("portal-review"), actor_id="operator-1")
        with pytest.raises(RegistryValidationError, match="evidence"):
            service.review_portal_domain(
                "portal-review", status=OfficialDomainStatus.VERIFIED, evidence=[], reviewed_by="reviewer",
                reviewed_at=NOW, actor_id="operator-1", reason="checked",
            )
        portal = service.review_portal_domain(
            "portal-review", status=OfficialDomainStatus.VERIFIED, evidence=["https://evidence.example/review"],
            reviewed_by="reviewer", reviewed_at=NOW, actor_id="operator-1", reason="manual confirmation",
        )
        assert portal.official_domain_status == "verified"
        assert portal.availability_status == "unknown"
        service.record_portal_availability("portal-review", status=AvailabilityStatus.UNAVAILABLE, checked_at=NOW,
            actor_id="operator-1", reason="manual check")
        assert portal.official_domain_status == "verified"
        assert portal.availability_status == "unavailable"


def test_duplicate_scope_mappings_and_invalid_references_are_rejected(session_factory) -> None:
    with session_factory.begin() as session:
        _seed(session)
        repository = RegistryRepository(session)
        repository.create_portal(_portal("portal-map"))
        service = RegistryService(session)
        service.add_portal_jurisdiction(PortalJurisdictionCreate(
            portal_id="portal-map", jurisdiction_id="state-karnataka",
        ), actor_id="operator-1")
        service.add_portal_category(PortalCategoryCreate(portal_id="portal-map", category=Category.HEALTH), actor_id="operator-1")
    with pytest.raises(RegistryConflict):
        with session_factory.begin() as session:
            RegistryRepository(session).add_portal_jurisdiction(PortalJurisdictionCreate(
                portal_id="portal-map", jurisdiction_id="state-karnataka",
            ))
    with pytest.raises(RegistryConflict):
        with session_factory.begin() as session:
            RegistryRepository(session).add_portal_category(PortalCategoryCreate(portal_id="portal-map", category=Category.HEALTH))
    with pytest.raises(RegistryConflict):
        with session_factory.begin() as session:
            RegistryRepository(session).add_portal_jurisdiction(PortalJurisdictionCreate(
                portal_id="portal-map", jurisdiction_id="missing-jurisdiction",
            ))
    with pytest.raises(ValidationError):
        PortalCategoryCreate.model_validate({"portal_id": "portal-map", "category": "imaginary"})
    with pytest.raises(IntegrityError):
        with session_factory.begin() as session:
            session.add(PortalCategoryORM(portal_id="portal-map", category="imaginary"))
            session.flush()


def test_research_task_lifecycle_requires_reasons_and_completion_evidence(session_factory) -> None:
    with session_factory.begin() as session:
        _seed(session)
        service = RegistryService(session)
        task = ResearchTaskCreate(
            task_id="task-karnataka-health", jurisdiction_id="state-karnataka", category=Category.HEALTH,
            task_type=ResearchTaskType.JURISDICTION_CATEGORY_RESEARCH, created_by="operator-1",
        )
        service.create_task(task)
        service.transition_task(task.task_id, ResearchTaskTransition(status=ResearchTaskStatus.IN_PROGRESS, actor_id="operator-1"))
        with pytest.raises(RegistryValidationError, match="reason"):
            service.transition_task(task.task_id, ResearchTaskTransition(status=ResearchTaskStatus.BLOCKED, actor_id="operator-1"))
        service.transition_task(task.task_id, ResearchTaskTransition(
            status=ResearchTaskStatus.BLOCKED, actor_id="operator-1", reason="Awaiting an official response",
        ))
        service.transition_task(task.task_id, ResearchTaskTransition(status=ResearchTaskStatus.IN_PROGRESS, actor_id="operator-1"))
        with pytest.raises(RegistryValidationError, match="Completion requires"):
            service.transition_task(task.task_id, ResearchTaskTransition(status=ResearchTaskStatus.COMPLETED, actor_id="operator-1"))
        completed = service.transition_task(task.task_id, ResearchTaskTransition(
            status=ResearchTaskStatus.COMPLETED, actor_id="operator-1", completed_at=NOW,
            completion_outcome=ResearchOutcome.NO_CANDIDATES_FOUND, completion_notes="Research completed; no candidates found in reviewed sources.",
            completion_method="Manual portal review", evidence_references=["https://evidence.example/report"],
        ))
        assert completed.status == "completed"
        assert completed.completion_outcome == "no_candidates_found"

    with pytest.raises(ValidationError):
        ResearchTaskCreate(
            task_id="task-invalid-blocked", jurisdiction_id="state-karnataka", task_type=ResearchTaskType.FOLLOW_UP,
            status=ResearchTaskStatus.BLOCKED, created_by="operator-1",
        )
    with pytest.raises(ValidationError):
        ResearchTaskCreate(task_id="task-no-scope", task_type=ResearchTaskType.FOLLOW_UP, created_by="operator-1")


def test_blocked_task_resume_and_cancel_clear_current_reason_but_preserve_audit(session_factory) -> None:
    with session_factory.begin() as session:
        _seed(session)
        service = RegistryService(session)
        for task_id in ("task-resume-blocked", "task-cancel-blocked"):
            service.create_task(ResearchTaskCreate(
                task_id=task_id, jurisdiction_id="state-karnataka", task_type=ResearchTaskType.FOLLOW_UP,
                created_by="operator-1",
            ))
            service.transition_task(task_id, ResearchTaskTransition(
                status=ResearchTaskStatus.IN_PROGRESS, actor_id="operator-1",
            ))
            service.transition_task(task_id, ResearchTaskTransition(
                status=ResearchTaskStatus.BLOCKED, actor_id="operator-1", reason=f"Blocking {task_id}",
            ))

        resumed = service.transition_task("task-resume-blocked", ResearchTaskTransition(
            status=ResearchTaskStatus.IN_PROGRESS, actor_id="operator-1",
        ))
        cancelled = service.transition_task("task-cancel-blocked", ResearchTaskTransition(
            status=ResearchTaskStatus.CANCELLED, actor_id="operator-1", reason="Scope withdrawn",
        ))
        assert resumed.status == "in_progress" and resumed.blocked_reason is None
        assert cancelled.status == "cancelled" and cancelled.blocked_reason is None
        assert cancelled.cancelled_reason == "Scope withdrawn"

        for task_id, expected_status in (("task-resume-blocked", "in_progress"), ("task-cancel-blocked", "cancelled")):
            events = list(session.scalars(select(RegistryChangeEventORM).where(
                RegistryChangeEventORM.research_task_id == task_id,
                RegistryChangeEventORM.action == AuditAction.STATUS_CHANGED.value,
            ).order_by(RegistryChangeEventORM.created_at)))
            status_event = next((event for event in events if (
                event.before_after.get("status", {}).get("after") == expected_status
                and "blocked_reason" in event.before_after
            )), None)
            assert status_event is not None
            assert status_event.before_after["status"]["after"] == expected_status
            assert status_event.before_after["blocked_reason"]["before"] == f"Blocking {task_id}"
            assert status_event.before_after["blocked_reason"]["after"] is None

    with session_factory() as session:
        resumed = session.get(ResearchTaskORM, "task-resume-blocked")
        cancelled = session.get(ResearchTaskORM, "task-cancel-blocked")
        assert resumed.status == "in_progress" and resumed.blocked_reason is None
        assert cancelled.status == "cancelled" and cancelled.blocked_reason is None
        assert cancelled.cancelled_reason == "Scope withdrawn"


def test_task_cancel_requires_reason_and_completed_task_is_terminal(session_factory) -> None:
    with session_factory.begin() as session:
        _seed(session)
        service = RegistryService(session)
        task_input = ResearchTaskCreate(task_id="task-cancel", jurisdiction_id="state-karnataka",
            task_type=ResearchTaskType.FOLLOW_UP, created_by="operator-1")
        service.create_task(task_input)
        with pytest.raises(RegistryValidationError, match="reason"):
            service.transition_task(task_input.task_id, ResearchTaskTransition(status=ResearchTaskStatus.CANCELLED, actor_id="operator-1"))
        cancelled = service.transition_task(task_input.task_id, ResearchTaskTransition(status=ResearchTaskStatus.CANCELLED,
            actor_id="operator-1", reason="Scope withdrawn"))
        audit_count = len(list(session.scalars(select(RegistryChangeEventORM).where(
            RegistryChangeEventORM.research_task_id == task_input.task_id,
        ))))
        with pytest.raises(RegistryValidationError, match="Cannot transition"):
            service.transition_task(task_input.task_id, ResearchTaskTransition(status=ResearchTaskStatus.IN_PROGRESS, actor_id="operator-1"))
        stored = session.get(ResearchTaskORM, task_input.task_id)
        assert cancelled.status == stored.status == "cancelled"
        assert stored.blocked_reason is None and stored.cancelled_reason == "Scope withdrawn"
        assert len(list(session.scalars(select(RegistryChangeEventORM).where(
            RegistryChangeEventORM.research_task_id == task_input.task_id,
        )))) == audit_count


def test_specialized_research_tasks_require_their_declared_scope(session_factory) -> None:
    with pytest.raises(ValidationError, match="portal_id"):
        ResearchTaskCreate(task_id="task-portal", task_type=ResearchTaskType.PORTAL_REVIEW, created_by="operator")
    with pytest.raises(ValidationError, match="both scope fields"):
        ResearchTaskCreate(task_id="task-cell", jurisdiction_id="state-karnataka",
            task_type=ResearchTaskType.JURISDICTION_CATEGORY_RESEARCH, created_by="operator")
    with pytest.raises(ValidationError, match="authority_id"):
        ResearchTaskCreate(task_id="task-authority", task_type=ResearchTaskType.AUTHORITY_RESEARCH, created_by="operator")
    with pytest.raises(ValidationError, match="source_id"):
        ResearchTaskCreate(task_id="task-source", task_type=ResearchTaskType.SOURCE_REVIEW, created_by="operator")

    with session_factory.begin() as session:
        _seed(session)
        session.add(SourceORM(
            source_id="SRC-TST-0001", title="Synthetic source for registry FK test", publisher="Test publisher",
            source_type="other_official", jurisdiction_level="state", jurisdiction_name="Karnataka",
            verification_status="unverified", effective_from=None, effective_until=None, payload={},
        ))
        session.flush()
        task = ResearchTaskCreate(
            task_id="task-source-valid", source_id="SRC-TST-0001", task_type=ResearchTaskType.SOURCE_REVIEW,
            created_by="operator",
        )
        row = RegistryService(session).create_task(task)
        assert row.source_id == "SRC-TST-0001"



def test_coverage_assessments_preserve_history_and_have_one_current_cell(session_factory) -> None:
    with session_factory.begin() as session:
        _seed(session)
        repo = RegistryRepository(session)
        assert repo.get_current_assessment("state-karnataka", Category.HEALTH.value) is None
        service = RegistryService(session)
        first = CoverageAssessmentCreate(
            assessment_id="assessment-1", jurisdiction_id="state-karnataka", category=Category.HEALTH,
            status=CoverageStatus.IN_PROGRESS,
        )
        service.record_coverage_assessment(first, actor_id="operator-1")
    with session_factory.begin() as session:
        second = CoverageAssessmentCreate(
            assessment_id="assessment-2", jurisdiction_id="state-karnataka", category=Category.HEALTH,
            status=CoverageStatus.COMPLETED_NO_CANDIDATES, assessment_method=AssessmentMethod.MANUAL_RESEARCH,
            assessed_at=NOW, evidence_references=["https://evidence.example/scope-report"],
            assessment_notes="No candidate records found in the reviewed material.",
        )
        current = RegistryService(session).record_coverage_assessment(second, actor_id="operator-1")
        assert current.supersedes_assessment_id == "assessment-1"
        assert current.is_current is True
    with session_factory() as session:
        history = RegistryRepository(session).list_assessment_history("state-karnataka", Category.HEALTH.value)
        assert [(item.assessment_id, item.is_current) for item in history] == [("assessment-1", False), ("assessment-2", True)]
        assert RegistryRepository(session).get_current_assessment("state-karnataka", Category.HEALTH.value).assessment_id == "assessment-2"


def test_completed_coverage_requires_evidence_and_preserves_no_candidates_meaning() -> None:
    with pytest.raises(ValidationError, match="requires method"):
        CoverageAssessmentCreate(
            assessment_id="assessment-invalid", jurisdiction_id="state-karnataka", category=Category.HEALTH,
            status=CoverageStatus.COMPLETED_NO_CANDIDATES,
        )


@pytest.mark.parametrize("status", [CoverageStatus.BLOCKED, CoverageStatus.RECHECK_DUE])
def test_coverage_statuses_remain_distinct_and_blocked_requires_reason(session_factory, status) -> None:
    base = dict(
        assessment_id=f"assessment-{status.value}", jurisdiction_id="state-karnataka",
        category=Category.HEALTH, status=status,
    )
    if status is CoverageStatus.BLOCKED:
        with pytest.raises(ValidationError, match="requires a reason"):
            CoverageAssessmentCreate(**base)
        base["status_reason"] = "Evidence review is waiting on clarification."
    assessment = CoverageAssessmentCreate(**base)
    assert assessment.status is status
    with session_factory.begin() as session:
        _seed(session)
        RegistryService(session).record_coverage_assessment(assessment, actor_id="operator-1")
    with session_factory() as session:
        row = RegistryRepository(session).get_current_assessment("state-karnataka", Category.HEALTH.value)
        assert row.status == status.value


def test_audit_events_have_typed_targets_and_are_append_only(session_factory) -> None:
    with session_factory.begin() as session:
        _seed(session)
        event = RegistryChangeEvent(
            event_id="evt-test-valid", actor_id="operator-1", action=AuditAction.CREATED,
            entity_type="jurisdiction", jurisdiction_id="state-karnataka",
        )
        RegistryRepository(session).add_audit_event(event)
    with pytest.raises(ValidationError, match="exactly one"):
        RegistryChangeEvent(
            event_id="evt-test-invalid", actor_id="operator-1", action=AuditAction.CREATED,
            entity_type="jurisdiction", jurisdiction_id="state-karnataka", portal_id="portal-x",
        )
    with pytest.raises(IntegrityError):
        with session_factory.begin() as session:
            session.execute(text("UPDATE registry_change_events SET context='changed' WHERE event_id='evt-test-valid'"))
    with pytest.raises(IntegrityError):
        with session_factory.begin() as session:
            session.execute(text("DELETE FROM registry_change_events WHERE event_id='evt-test-valid'"))
    with pytest.raises(RegistryConflict):
        with session_factory.begin() as session:
            RegistryRepository(session).add_audit_event(RegistryChangeEvent(
                event_id="evt-dangling", actor_id="operator-1", action=AuditAction.CREATED,
                entity_type="jurisdiction", jurisdiction_id="no-such-jurisdiction",
            ))


def test_mutation_and_audit_are_rolled_back_together(session_factory) -> None:
    _metadata, records = load_jurisdiction_reference_data(DATA_PATH)
    with pytest.raises(RuntimeError):
        with session_factory.begin() as session:
            RegistryService(session).create_jurisdiction(records[0], actor_id="operator-1")
            raise RuntimeError("force rollback")
    with session_factory() as session:
        assert session.get(JurisdictionORM, "central-government") is None
        assert session.scalar(select(RegistryChangeEventORM)) is None


def test_registry_migration_upgrade_downgrade_reupgrade_preserves_existing_rows(tmp_path: Path) -> None:
    db_path = tmp_path / "registry-migration.sqlite3"
    database_url = f"sqlite:///{db_path}"
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.attributes["database_url"] = database_url
    command.upgrade(config, "0001_initial_persistence")
    from app.db.models import SchemeORM

    engine = create_engine_for_url(database_url)
    with sessionmaker(bind=engine)() as session:
        with session.begin():
            session.add(SchemeORM(
                scheme_id="SCH-KEEP-001", name="Existing", jurisdiction_level="central",
                jurisdiction_name="Central", state_or_ut_code=None, categories=["health"],
                verification_status="unverified", record_version=1, payload={"scheme_id": "SCH-KEEP-001", "opaque": {"v": 1}},
            ))
    engine.dispose()

    command.upgrade(config, "head")
    command.check(config)
    engine = create_engine_for_url(database_url)
    try:
        names = set(inspect(engine).get_table_names())
        expected = {
            "jurisdictions", "authorities", "portals", "portal_jurisdictions", "portal_categories",
            "research_tasks", "coverage_assessments", "registry_change_events",
        }
        assert expected.issubset(names)
        with sessionmaker(bind=engine)() as session:
            existing = session.get(SchemeORM, "SCH-KEEP-001")
            assert existing.payload == {"scheme_id": "SCH-KEEP-001", "opaque": {"v": 1}}
        with engine.connect() as connection:
            trigger_names = set(connection.execute(text("SELECT name FROM sqlite_master WHERE type='trigger'")).scalars())
            assert {
                "trg_authorities_prevent_parent_cycle",
                "trg_registry_change_events_no_update",
                "trg_registry_change_events_no_delete",
            }.issubset(trigger_names)
    finally:
        engine.dispose()

    command.downgrade(config, "0001_initial_persistence")
    engine = create_engine_for_url(database_url)
    try:
        names = set(inspect(engine).get_table_names())
        assert not names.intersection({
            "jurisdictions", "authorities", "portals", "portal_jurisdictions", "portal_categories",
            "research_tasks", "coverage_assessments", "registry_change_events",
        })
        assert {"schemes", "sources", "eligibility_rules"}.issubset(names)
    finally:
        engine.dispose()

    command.upgrade(config, "head")
    command.check(config)
    engine = create_engine_for_url(database_url)
    try:
        assert "jurisdictions" in inspect(engine).get_table_names()
        with sessionmaker(bind=engine)() as session:
            assert session.get(SchemeORM, "SCH-KEEP-001").payload["opaque"] == {"v": 1}
    finally:
        engine.dispose()
