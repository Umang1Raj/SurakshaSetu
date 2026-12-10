"""Read-only import planning tests using temporary knowledge bases and SQLite."""

import json
import shutil
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import func, select, text
from sqlalchemy.orm import sessionmaker

from app.cli.import_knowledge_base import render_report
from app.db.models import EligibilityRuleORM, SchemeORM, SourceORM
from app.db.repositories import EligibilityRuleRepository, SchemeRepository, SourceRepository
from app.db.session import create_engine_for_url
from app.schemas.knowledge_base import EligibilityRuleRecord, SchemeRecord, SourceRecord
from app.services.knowledge_base_importer import BACKEND_DIR, build_import_plan

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "knowledge-base" / "examples" / "synthetic"


@pytest.fixture
def kb_dir(tmp_path: Path) -> Path:
    root = tmp_path / "knowledge-base"
    shutil.copytree(ROOT / "knowledge-base" / "schemas", root / "schemas")
    for folder in ("schemes", "sources", "eligibility-rules"):
        (root / folder).mkdir(parents=True)
    (root / "examples" / "synthetic").mkdir(parents=True)
    return root


def copy_record(kb_dir: Path, kind: str, record_id: str, *, synthetic: bool = False) -> Path:
    folder = "eligibility-rules" if kind == "eligibility_rules" else kind
    base = kb_dir / "examples" / "synthetic" if synthetic else kb_dir
    target = base / folder / f"{record_id}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(FIXTURES / folder / f"{record_id}.json", target)
    return target


def copy_full_fixture_set(kb_dir: Path) -> None:
    copy_record(kb_dir, "schemes", "SCH-KA-0001")
    copy_record(kb_dir, "sources", "SRC-KA-0001")
    for rid in ("RULE-KA-0001", "RULE-KA-0002", "RULE-KA-0003"):
        copy_record(kb_dir, "eligibility_rules", rid)


def setup_database(tmp_path: Path):
    db_path = tmp_path / "test-import.sqlite3"
    url = f"sqlite:///{db_path}"
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.attributes["database_url"] = url
    command.upgrade(config, "head")
    command.check(config)
    return url, create_engine_for_url(url)


def _load_models(kb_dir: Path):
    scheme = SchemeRecord.model_validate(json.loads((kb_dir / "schemes/SCH-KA-0001.json").read_text()))
    source = SourceRecord.model_validate(json.loads((kb_dir / "sources/SRC-KA-0001.json").read_text()))
    rule = EligibilityRuleRecord.model_validate(
        json.loads((kb_dir / "eligibility-rules/RULE-KA-0001.json").read_text())
    )
    return scheme, source, rule


def test_new_records_are_planned_as_create_without_writes(kb_dir, tmp_path) -> None:
    copy_full_fixture_set(kb_dir)
    url, engine = setup_database(tmp_path)
    try:
        before = _row_counts(engine)
        plan = build_import_plan(kb_dir, database_url=url)
        assert plan.counts("schemes") == {"create": 1, "update": 0, "unchanged": 0}
        assert plan.counts("sources")["create"] == 1
        assert plan.counts("eligibility_rules")["create"] == 3
        assert _row_counts(engine) == before == {"schemes": 0, "sources": 0, "eligibility_rules": 0}
    finally:
        engine.dispose()


def test_existing_records_classify_unchanged_and_updates_without_writes(kb_dir, tmp_path) -> None:
    copy_full_fixture_set(kb_dir)
    scheme, source, rule = _load_models(kb_dir)
    updated = scheme.model_copy(update={"name": "Changed only in input"})
    (kb_dir / "schemes/SCH-KA-0001.json").write_text(updated.model_dump_json(), encoding="utf-8")
    url, engine = setup_database(tmp_path)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory.begin() as session:
        SchemeRepository(session).create(scheme)
        SourceRepository(session).create(source)
        EligibilityRuleRepository(session).create(rule)
    before = _row_counts(engine)
    try:
        plan = build_import_plan(kb_dir, database_url=url)
        assert plan.counts("schemes") == {"create": 0, "update": 1, "unchanged": 0}
        assert plan.counts("sources")["unchanged"] == 1
        assert plan.counts("eligibility_rules")["unchanged"] == 1
        assert _row_counts(engine) == before
        with factory() as session:
            assert session.get(SchemeORM, scheme.scheme_id).name == scheme.name
            assert session.get(SchemeORM, scheme.scheme_id).payload == scheme.model_dump(mode="json")
    finally:
        engine.dispose()


def test_canonical_comparison_ignores_object_key_order_and_default_omissions(kb_dir, tmp_path) -> None:
    copy_full_fixture_set(kb_dir)
    scheme_path = kb_dir / "schemes/SCH-KA-0001.json"
    raw = json.loads(scheme_path.read_text(encoding="utf-8"))
    raw["translations"] = {}
    raw.pop("translations")
    scheme_path.write_text(json.dumps(dict(reversed(list(raw.items())))), encoding="utf-8")
    scheme, _, _ = _load_models(kb_dir)
    assert scheme.translations == {}
    url, engine = setup_database(tmp_path)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory.begin() as session:
        SchemeRepository(session).create(scheme)
    plan = build_import_plan(kb_dir, database_url=url)
    assert plan.counts("schemes")["unchanged"] == 1
    engine.dispose()


def test_nested_dates_enums_nulls_and_timezone_round_trip_comparison(kb_dir, tmp_path) -> None:
    copy_full_fixture_set(kb_dir)
    source_path = kb_dir / "sources/SRC-KA-0001.json"
    source_json = json.loads(source_path.read_text(encoding="utf-8"))
    source_json["published_at"] = "2025-04-01"
    source_json["effective_from"] = "2025-04-15"
    source_path.write_text(json.dumps(source_json), encoding="utf-8")
    scheme, source, rule = _load_models(kb_dir)
    assert source.published_at.isoformat() == "2025-04-01"
    assert source.effective_from.isoformat() == "2025-04-15"
    url, engine = setup_database(tmp_path)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory.begin() as session:
        SchemeRepository(session).create(scheme)
        SourceRepository(session).create(source)
        EligibilityRuleRepository(session).create(rule)
        for record_id in ("RULE-KA-0002", "RULE-KA-0003"):
            path = kb_dir / "eligibility-rules" / f"{record_id}.json"
            EligibilityRuleRepository(session).create(
                EligibilityRuleRecord.model_validate(json.loads(path.read_text(encoding="utf-8")))
            )
    plan = build_import_plan(kb_dir, database_url=url)
    assert all(plan.counts(kind)["unchanged"] == plan.validated[kind] for kind in plan.validated)
    engine.dispose()


def test_synthetic_files_are_not_discovered(kb_dir, tmp_path) -> None:
    copy_record(kb_dir, "schemes", "SCH-KA-0001", synthetic=True)
    url, engine = setup_database(tmp_path)
    plan = build_import_plan(kb_dir, database_url=url)
    assert plan.discovered == {"schemes": 0, "sources": 0, "eligibility_rules": 0}
    assert "No production records" in render_report(plan)
    engine.dispose()


def test_empty_production_dataset_does_not_prune_existing_records(kb_dir, tmp_path) -> None:
    url, engine = setup_database(tmp_path)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    scheme = SchemeRecord.model_validate(
        json.loads((FIXTURES / "schemes/SCH-KA-0001.json").read_text(encoding="utf-8"))
    )
    with factory.begin() as session:
        SchemeRepository(session).create(scheme)
    before = _row_counts(engine)
    plan = build_import_plan(kb_dir, database_url=url)
    assert plan.discovered["schemes"] == 0
    assert _row_counts(engine) == before
    engine.dispose()


def test_invalid_dataset_fails_before_database_comparison(kb_dir, tmp_path) -> None:
    (kb_dir / "schemes/BAD.json").write_text("not json", encoding="utf-8")
    url, engine = setup_database(tmp_path)
    with pytest.raises(ValueError, match="BAD.json"):
        build_import_plan(kb_dir, database_url=url)
    assert _row_counts(engine) == {"schemes": 0, "sources": 0, "eligibility_rules": 0}
    engine.dispose()


def test_missing_database_is_not_created(kb_dir, tmp_path) -> None:
    missing = tmp_path / "missing.sqlite3"
    with pytest.raises(ValueError, match="alembic upgrade head"):
        build_import_plan(kb_dir, database_url=f"sqlite:///{missing}")
    assert not missing.exists()


def test_incomplete_migration_is_rejected(kb_dir, tmp_path) -> None:
    url = f"sqlite:///{tmp_path / 'unmigrated.sqlite3'}"
    path = tmp_path / "unmigrated.sqlite3"
    path.touch()
    with pytest.raises(ValueError, match="alembic upgrade head"):
        build_import_plan(kb_dir, database_url=url)


def test_outdated_alembic_revision_is_rejected(kb_dir, tmp_path) -> None:
    url, engine = setup_database(tmp_path)
    with engine.begin() as connection:
        connection.execute(text("UPDATE alembic_version SET version_num = 'outdated'"))
    with pytest.raises(ValueError, match="expected.*alembic upgrade head"):
        build_import_plan(kb_dir, database_url=url)
    engine.dispose()


def test_report_includes_counts_by_record_type(kb_dir, tmp_path) -> None:
    copy_full_fixture_set(kb_dir)
    url, engine = setup_database(tmp_path)
    report = render_report(build_import_plan(kb_dir, database_url=url))
    assert "Schemes: discovered 1, validated 1, create 1" in report
    assert "Sources: discovered 1, validated 1, create 1" in report
    assert "Eligibility rules: discovered 3, validated 3, create 3" in report
    assert "no database changes were made" in report
    engine.dispose()


def _row_counts(engine) -> dict[str, int]:
    with engine.connect() as connection:
        return {
            table: connection.scalar(select(func.count()).select_from(
                {"schemes": SchemeORM, "sources": SourceORM, "eligibility_rules": EligibilityRuleORM}[table]
            ))
            for table in ("schemes", "sources", "eligibility_rules")
        }
