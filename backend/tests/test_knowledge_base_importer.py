"""Read-only import planning tests using temporary knowledge bases and SQLite."""

import json
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event, Lock

import pytest
from alembic import command
from alembic.config import Config
from jsonschema import Draft202012Validator, FormatChecker
from pydantic import ValidationError
from sqlalchemy import event, func, select, text
from sqlalchemy.orm import sessionmaker

from app.cli import import_knowledge_base as import_cli
from app.cli.import_knowledge_base import render_report
from app.db.models import EligibilityRuleORM, SchemeORM, SourceORM
from app.db.repositories import EligibilityRuleRepository, SchemeRepository, SourceRepository
from app.db.session import create_engine_for_url
from app.schemas.knowledge_base import EligibilityRuleRecord, SchemeRecord, SourceRecord
from app.services import knowledge_base_importer as importer
from app.services.knowledge_base_importer import (
    BACKEND_DIR,
    ImportApplyError,
    ImportPlan,
    apply_import,
    build_import_plan,
)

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
    assert "Schemes: discovered 1, validated 1, would create 1" in report
    assert "Sources: discovered 1, validated 1, would create 1" in report
    assert "Eligibility rules: discovered 3, validated 3, would create 3" in report
    assert "no database changes were made" in report
    engine.dispose()


def test_apply_creates_all_record_types_and_reports_commit(kb_dir, tmp_path) -> None:
    copy_full_fixture_set(kb_dir)
    url, engine = setup_database(tmp_path)
    try:
        plan = apply_import(kb_dir, database_url=url)
        assert not plan.dry_run
        assert plan.counts("schemes")["create"] == 1
        assert plan.counts("sources")["create"] == 1
        assert plan.counts("eligibility_rules")["create"] == 3
        assert _row_counts(engine) == {"schemes": 1, "sources": 1, "eligibility_rules": 3}
        assert "transaction committed successfully" in render_report(plan)
        assert "created 1" in render_report(plan)
    finally:
        engine.dispose()


def test_apply_updates_changed_records_and_leaves_identical_ones(kb_dir, tmp_path) -> None:
    copy_full_fixture_set(kb_dir)
    url, engine = setup_database(tmp_path)
    try:
        apply_import(kb_dir, database_url=url)
        path = kb_dir / "schemes/SCH-KA-0001.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["name"] = "Updated scheme title"
        path.write_text(json.dumps(data), encoding="utf-8")
        source_path = kb_dir / "sources/SRC-KA-0001.json"
        source_data = json.loads(source_path.read_text(encoding="utf-8"))
        source_data["title"] = "Updated source title"
        source_path.write_text(json.dumps(source_data), encoding="utf-8")
        rule_path = kb_dir / "eligibility-rules/RULE-KA-0001.json"
        rule_data = json.loads(rule_path.read_text(encoding="utf-8"))
        rule_data["description"] = "Updated eligibility description."
        rule_path.write_text(json.dumps(rule_data), encoding="utf-8")

        plan = apply_import(kb_dir, database_url=url)
        assert plan.counts("schemes")["update"] == 1
        assert plan.counts("sources")["update"] == 1
        assert plan.counts("eligibility_rules")["update"] == 1
        assert plan.counts("eligibility_rules")["unchanged"] == 2
        factory = sessionmaker(bind=engine)
        with factory() as session:
            assert SchemeRepository(session).get("SCH-KA-0001").name == "Updated scheme title"
            assert SourceRepository(session).get("SRC-KA-0001").title == "Updated source title"
            assert EligibilityRuleRepository(session).get("RULE-KA-0001").description == (
                "Updated eligibility description."
            )
    finally:
        engine.dispose()


def test_apply_is_idempotent(kb_dir, tmp_path) -> None:
    copy_full_fixture_set(kb_dir)
    url, engine = setup_database(tmp_path)
    try:
        apply_import(kb_dir, database_url=url)
        second = apply_import(kb_dir, database_url=url)
        for kind in second.validated:
            assert second.counts(kind) == {
                "create": 0, "update": 0, "unchanged": second.validated[kind]
            }
        assert _row_counts(engine) == {"schemes": 1, "sources": 1, "eligibility_rules": 3}
    finally:
        engine.dispose()


def test_apply_preserves_nested_dates_enums_nulls_and_timezone_offsets(kb_dir, tmp_path) -> None:
    copy_full_fixture_set(kb_dir)
    source_path = kb_dir / "sources/SRC-KA-0001.json"
    source_data = json.loads(source_path.read_text(encoding="utf-8"))
    source_data["published_at"] = "2025-04-01"
    source_data["retrieved_at"] = "2025-04-01T12:34:56+05:30"
    source_data["last_checked_at"] = None
    source_path.write_text(json.dumps(source_data), encoding="utf-8")
    url, engine = setup_database(tmp_path)
    try:
        apply_import(kb_dir, database_url=url)
        expected_scheme, expected_source, expected_rule = _load_models(kb_dir)
        factory = sessionmaker(bind=engine)
        with factory() as session:
            scheme = SchemeRepository(session).get(expected_scheme.scheme_id)
            source = SourceRepository(session).get(expected_source.source_id)
            rule = EligibilityRuleRepository(session).get(expected_rule.rule_id)
            assert scheme.model_dump(mode="json") == expected_scheme.model_dump(mode="json")
            assert source.model_dump(mode="json") == expected_source.model_dump(mode="json")
            assert rule.model_dump(mode="json") == expected_rule.model_dump(mode="json")
            assert source.retrieved_at.utcoffset().total_seconds() == 19800
            assert source.last_checked_at is None
    finally:
        engine.dispose()


def test_failure_after_scheme_write_rolls_back_entire_apply(kb_dir, tmp_path, monkeypatch) -> None:
    copy_full_fixture_set(kb_dir)
    url, engine = setup_database(tmp_path)
    original_create = SourceRepository.create

    def write_then_fail(repository, record):
        original_create(repository, record)
        raise RuntimeError("injected failure")

    monkeypatch.setattr(SourceRepository, "create", write_then_fail)
    try:
        with pytest.raises(ImportApplyError, match="transaction was rolled back.*no partial import"):
            apply_import(kb_dir, database_url=url)
        assert _row_counts(engine) == {"schemes": 0, "sources": 0, "eligibility_rules": 0}
    finally:
        engine.dispose()


def test_validation_failure_does_not_change_database(kb_dir, tmp_path) -> None:
    url, engine = setup_database(tmp_path)
    existing = SchemeRecord.model_validate(
        json.loads((FIXTURES / "schemes/SCH-KA-0001.json").read_text(encoding="utf-8"))
    )
    factory = sessionmaker(bind=engine)
    with factory.begin() as session:
        SchemeRepository(session).create(existing)
    before = _row_counts(engine)
    (kb_dir / "schemes/BAD.json").write_text("{", encoding="utf-8")
    try:
        with pytest.raises(ValueError, match="BAD.json"):
            apply_import(kb_dir, database_url=url)
        assert _row_counts(engine) == before
    finally:
        engine.dispose()


def test_apply_missing_database_does_not_create_or_migrate(kb_dir, tmp_path) -> None:
    missing = tmp_path / "never-created.sqlite3"
    with pytest.raises(ValueError, match="alembic upgrade head"):
        apply_import(kb_dir, database_url=f"sqlite:///{missing}")
    assert not missing.exists()


def test_apply_rejects_outdated_revision_without_changes(kb_dir, tmp_path) -> None:
    url, engine = setup_database(tmp_path)
    with engine.begin() as connection:
        connection.execute(text("UPDATE alembic_version SET version_num = 'old-revision'"))
    before = _row_counts(engine)
    try:
        with pytest.raises(ValueError, match="expected.*alembic upgrade head"):
            apply_import(kb_dir, database_url=url)
        assert _row_counts(engine) == before
    finally:
        engine.dispose()


def test_apply_rejects_missing_required_tables_without_migrating(kb_dir, tmp_path) -> None:
    path = tmp_path / "incomplete.sqlite3"
    import sqlite3

    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE schemes (scheme_id TEXT PRIMARY KEY)")
    with pytest.raises(ValueError, match="missing persistence tables.*alembic upgrade head"):
        apply_import(kb_dir, database_url=f"sqlite:///{path}")
    with sqlite3.connect(path) as connection:
        table_names = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert table_names == {"schemes"}


def test_apply_never_deletes_records_absent_from_source_dataset(kb_dir, tmp_path) -> None:
    copy_full_fixture_set(kb_dir)
    url, engine = setup_database(tmp_path)
    extra_source = SourceRecord.model_validate(
        json.loads((FIXTURES / "sources/SRC-KA-0001.json").read_text(encoding="utf-8"))
    ).model_copy(update={"source_id": "SRC-KA-9999"})
    factory = sessionmaker(bind=engine)
    with factory.begin() as session:
        SourceRepository(session).create(extra_source)
    try:
        apply_import(kb_dir, database_url=url)
        assert _row_counts(engine)["sources"] == 2
        with factory() as session:
            assert SourceRepository(session).get("SRC-KA-9999") is not None
    finally:
        engine.dispose()


def test_apply_empty_dataset_performs_no_writes(kb_dir, tmp_path) -> None:
    url, engine = setup_database(tmp_path)
    try:
        plan = apply_import(kb_dir, database_url=url)
        assert plan.discovered == {"schemes": 0, "sources": 0, "eligibility_rules": 0}
        assert _row_counts(engine) == {"schemes": 0, "sources": 0, "eligibility_rules": 0}
    finally:
        engine.dispose()


def test_apply_cli_flag_uses_configured_database_and_directory(kb_dir, tmp_path, monkeypatch, capsys) -> None:
    copy_full_fixture_set(kb_dir)
    url, engine = setup_database(tmp_path)
    monkeypatch.setattr(importer, "get_settings", lambda: type("Settings", (), {"database_url": url})())
    try:
        assert import_cli.main(["--apply", "--knowledge-base-dir", str(kb_dir)]) == 0
        output = capsys.readouterr().out
        assert "Mode: APPLY" in output
        assert _row_counts(engine) == {"schemes": 1, "sources": 1, "eligibility_rules": 3}
    finally:
        engine.dispose()


def test_cli_defaults_to_dry_run_and_rejects_contradictory_modes(monkeypatch, capsys) -> None:
    seen = []
    monkeypatch.setattr(import_cli, "build_import_plan", lambda path: seen.append("dry") or ImportPlan(
        discovered={"schemes": 0, "sources": 0, "eligibility_rules": 0},
        validated={"schemes": 0, "sources": 0, "eligibility_rules": 0},
        records={"schemes": (), "sources": (), "eligibility_rules": ()},
    ))
    monkeypatch.setattr(import_cli, "apply_import", lambda path: seen.append("apply"))
    assert import_cli.main([]) == 0
    assert seen == ["dry"]
    capsys.readouterr()
    with pytest.raises(SystemExit):
        import_cli.main(["--apply", "--dry-run"])


def test_importer_cli_redacts_json_schema_rejected_values(kb_dir, capsys) -> None:
    path = copy_record(kb_dir, "schemes", "SCH-KA-0001")
    record = json.loads(path.read_text(encoding="utf-8"))
    record["unexpected"] = "sentinel-content"
    path.write_text(json.dumps(record), encoding="utf-8")

    assert import_cli.main(["--dry-run", "--knowledge-base-dir", str(kb_dir)]) == 1
    diagnostic = capsys.readouterr().err
    assert "SCH-KA-0001.json" in diagnostic
    assert "/unexpected" in diagnostic
    assert "additionalProperties" in diagnostic
    assert "sentinel-content" not in diagnostic


def test_importer_cli_redacts_pydantic_custom_error_before_database_access(
    kb_dir, tmp_path, monkeypatch, capsys
) -> None:
    copy_full_fixture_set(kb_dir)
    path = kb_dir / "schemes" / "SCH-KA-0001.json"
    record = json.loads(path.read_text(encoding="utf-8"))
    record["benefits"][0]["currency"] = "INR\n"
    record["benefits"][0]["description"] = "sentinel-content"
    path.write_text(json.dumps(record), encoding="utf-8")

    schema = json.loads((kb_dir / "schemas" / "scheme.schema.json").read_text(encoding="utf-8"))
    assert Draft202012Validator(schema, format_checker=FormatChecker()).is_valid(record)
    with pytest.raises(ValidationError) as original_error:
        SchemeRecord.model_validate(record)
    assert "currency must be a three-letter uppercase code" in str(original_error.value)
    assert original_error.value.errors(include_input=True)[0]["input"][
        "description"
    ] == "sentinel-content"

    missing_database = tmp_path / "must-not-be-opened.sqlite3"
    monkeypatch.setattr(
        importer,
        "get_settings",
        lambda: type("Settings", (), {"database_url": f"sqlite:///{missing_database}"})(),
    )
    database_checks = []

    def unexpected_database_access(database_url):
        database_checks.append(database_url)
        raise AssertionError("database preflight must not run for invalid records")

    monkeypatch.setattr(importer, "_check_database", unexpected_database_access)
    exit_code = import_cli.main(["--dry-run", "--knowledge-base-dir", str(kb_dir)])
    captured = capsys.readouterr()
    output = captured.out + captured.err

    assert exit_code != 0
    assert not database_checks
    assert not missing_database.exists()
    assert "schemes/SCH-KA-0001.json" in output
    assert "/benefits/0" in output
    assert "Pydantic error 'value_error'" in output
    assert "currency must be a three-letter uppercase code" not in output
    assert "input_value" not in output
    assert "sentinel-content" not in output
    assert "Traceback" not in output


def test_concurrent_apply_uses_single_writer_reservation_and_replans(
    kb_dir, tmp_path, monkeypatch
) -> None:
    copy_full_fixture_set(kb_dir)
    url, engine = setup_database(tmp_path)
    # Keep contention bounded and exercise the safe busy/retry path.
    contended_url = f"{url}?timeout=0.15"
    first_read_complete = Event()
    release_first = Event()
    guard = Lock()
    observed_reads = 0
    statements = []
    original_engine_factory = importer._create_apply_engine
    original_list = SchemeRepository.list

    def trace_apply_engine(database_url):
        apply_engine = original_engine_factory(database_url)
        event.listen(
            apply_engine,
            "before_cursor_execute",
            lambda connection, cursor, statement, parameters, context, executemany:
                statements.append(statement.strip().upper()),
        )
        return apply_engine

    monkeypatch.setattr(importer, "_create_apply_engine", trace_apply_engine)

    def pause_first_reader(repository, **kwargs):
        nonlocal observed_reads
        records = original_list(repository, **kwargs)
        with guard:
            observed_reads += 1
            should_pause = observed_reads == 1
        if should_pause:
            first_read_complete.set()
            assert release_first.wait(timeout=5)
        return records

    monkeypatch.setattr(SchemeRepository, "list", pause_first_reader)
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(apply_import, kb_dir, database_url=contended_url)
            assert first_read_complete.wait(timeout=5)
            assert statements[0] == "BEGIN IMMEDIATE"
            assert statements[1].startswith("SELECT")

            # The first importer has completed its first SELECT while holding
            # the IMMEDIATE reservation. The second importer must not plan from
            # a concurrent read; it waits, then fails safely at the busy limit.
            second = pool.submit(apply_import, kb_dir, database_url=contended_url)
            with pytest.raises(ImportApplyError, match="database is busy or locked; retry"):
                second.result(timeout=5)
            assert _row_counts(engine) == {"schemes": 0, "sources": 0, "eligibility_rules": 0}

            release_first.set()
            committed = first.result(timeout=5)
            assert committed.counts("schemes")["create"] == 1

        # A subsequent apply must re-read the committed database and classify
        # each imported row as unchanged rather than reuse an old plan.
        next_plan = apply_import(kb_dir, database_url=contended_url)
        assert next_plan.counts("schemes")["unchanged"] == 1
        assert next_plan.counts("sources")["unchanged"] == 1
        assert next_plan.counts("eligibility_rules")["unchanged"] == 3
        assert _row_counts(engine) == {"schemes": 1, "sources": 1, "eligibility_rules": 3}
    finally:
        release_first.set()
        engine.dispose()


def test_apply_never_reads_or_imports_synthetic_records(kb_dir, tmp_path) -> None:
    copy_full_fixture_set(kb_dir)
    copy_record(kb_dir, "schemes", "SCH-KA-0001", synthetic=True)
    url, engine = setup_database(tmp_path)
    try:
        plan = apply_import(kb_dir, database_url=url)
        assert plan.discovered["schemes"] == 1
        assert _row_counts(engine)["schemes"] == 1
    finally:
        engine.dispose()


def test_apply_does_not_modify_source_json_files(kb_dir, tmp_path) -> None:
    copy_full_fixture_set(kb_dir)
    files = sorted((folder for name in ("schemes", "sources", "eligibility-rules")
                    for folder in (kb_dir / name).rglob("*.json")))
    before = {path: path.read_bytes() for path in files}
    url, engine = setup_database(tmp_path)
    try:
        apply_import(kb_dir, database_url=url)
        assert {path: path.read_bytes() for path in files} == before
    finally:
        engine.dispose()


def _row_counts(engine) -> dict[str, int]:
    with engine.connect() as connection:
        return {
            table: connection.scalar(select(func.count()).select_from(
                {"schemes": SchemeORM, "sources": SourceORM, "eligibility_rules": EligibilityRuleORM}[table]
            ))
            for table in ("schemes", "sources", "eligibility_rules")
        }
