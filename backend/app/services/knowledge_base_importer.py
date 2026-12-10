"""Safe planning and transactional import of production knowledge-base records."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import sqlite3
from typing import Any

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.db.repositories import (
    EligibilityRuleRepository,
    PersistenceError,
    SchemeRepository,
    SourceRepository,
)
from app.db.session import create_engine_for_url
from app.schemas.knowledge_base import EligibilityRuleRecord, SchemeRecord, SourceRecord
from app.services.knowledge_base_validation import ValidatedDataset, validate_dataset

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPOSITORY_ROOT = BACKEND_DIR.parent
REQUIRED_TABLES = {"schemes", "sources", "eligibility_rules"}
PAGE_SIZE = 100


@dataclass(frozen=True)
class RecordPlan:
    action: str
    record_id: str


@dataclass(frozen=True)
class ImportPlan:
    discovered: dict[str, int]
    validated: dict[str, int]
    records: dict[str, tuple[RecordPlan, ...]]
    dry_run: bool = True

    def counts(self, kind: str) -> dict[str, int]:
        return {
            action: sum(item.action == action for item in self.records[kind])
            for action in ("create", "update", "unchanged")
        }


class ImportApplyError(RuntimeError):
    """A failed apply operation, guaranteed to have left no partial transaction."""


def _create_apply_engine(database_url: str):
    """Create a writer engine that reserves SQLite's single-writer slot on begin."""
    engine = create_engine_for_url(database_url)

    @event.listens_for(engine, "connect")
    def _disable_legacy_transaction_control(dbapi_connection: Any, connection_record: Any) -> None:
        del connection_record
        # Let SQLAlchemy's begin event below issue the real transaction command.
        dbapi_connection.isolation_level = None

    @event.listens_for(engine, "begin")
    def _begin_immediate(connection: Any) -> None:
        connection.exec_driver_sql("BEGIN IMMEDIATE")

    return engine


def _is_sqlite_busy(error: OperationalError) -> bool:
    original = error.orig
    code = getattr(original, "sqlite_errorcode", None)
    if code is not None and (code & 0xFF) in {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED}:
        return True
    message = str(original).lower()
    return "database is locked" in message or "database is busy" in message


def default_knowledge_base_dir() -> Path:
    return REPOSITORY_ROOT / "knowledge-base"


def _database_path(database_url: str) -> Path:
    url = make_url(database_url)
    if not url.drivername.startswith("sqlite") or not url.database or url.database == ":memory:":
        raise ValueError("Dry-run requires a configured file-backed SQLite DATABASE_URL.")
    path = Path(url.database).expanduser()
    return path.resolve() if path.is_absolute() else (Path.cwd() / path).resolve()


def _readonly_database_url(database_url: str, path: Path) -> str:
    url = make_url(database_url)
    # SQLite's URI mode=ro makes write attempts fail at the driver level.
    return str(url.set(database=f"file:{path}", query={"mode": "ro", "uri": "true"}))


def _check_database(database_url: str) -> tuple[str, Path]:
    path = _database_path(database_url)
    if not path.is_file():
        raise ValueError(f"SQLite database not found at {path}; run `alembic upgrade head` first.")
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    expected_revision = ScriptDirectory.from_config(config).get_current_head()
    engine = create_engine_for_url(_readonly_database_url(database_url, path))
    try:
        inspector = inspect(engine)
        tables = set(inspector.get_table_names())
        missing_tables = REQUIRED_TABLES - tables
        if missing_tables:
            raise ValueError(
                f"Database is missing persistence tables {sorted(missing_tables)}; "
                "run `alembic upgrade head`."
            )
        if "alembic_version" not in tables:
            raise ValueError("Database has no Alembic revision; run `alembic upgrade head`.")
        with engine.connect() as connection:
            revisions = set(connection.scalars(text("SELECT version_num FROM alembic_version")))
        if revisions != {expected_revision}:
            raise ValueError(
                f"Database migration revision is {sorted(revisions)}, expected "
                f"{expected_revision}; run `alembic upgrade head`."
            )
    finally:
        engine.dispose()
    return _readonly_database_url(database_url, path), path


def _list_all(repository: Any) -> list[Any]:
    records: list[Any] = []
    page = 1
    while True:
        batch = repository.list(page=page, page_size=PAGE_SIZE)
        records.extend(batch)
        if len(batch) < PAGE_SIZE:
            return records
        page += 1


def _classify(incoming: dict[str, Any], existing: list[Any], id_field: str) -> tuple[RecordPlan, ...]:
    current = {getattr(record, id_field): record.model_dump(mode="json") for record in existing}
    result = []
    for record_id, record in sorted(incoming.items()):
        payload = record.model_dump(mode="json")
        if record_id not in current:
            action = "create"
        elif payload == current[record_id]:
            action = "unchanged"
        else:
            action = "update"
        result.append(RecordPlan(action=action, record_id=record_id))
    return tuple(result)


def build_import_plan(
    knowledge_base_dir: Path | None = None,
    *,
    database_url: str | None = None,
    session_factory: sessionmaker[Session] | None = None,
) -> ImportPlan:
    """Validate production input and compare it using a read-only DB session."""
    database_url = database_url or get_settings().database_url
    dataset = _load_production_dataset(knowledge_base_dir)
    readonly_url, _ = _check_database(database_url)

    # Tests may inject a sessionmaker bound to a temporary, migrated database.
    # CLI operation uses its own read-only SQLite engine.
    engine = None
    if session_factory is None:
        engine = create_engine(readonly_url, connect_args={"uri": True, "check_same_thread": False})
        session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    try:
        with session_factory() as session:
            plans = _calculate_plans(dataset, session)
    finally:
        if engine is not None:
            engine.dispose()

    return _make_plan(dataset, plans, dry_run=True)


def _load_production_dataset(knowledge_base_dir: Path | None) -> ValidatedDataset:
    return validate_dataset(knowledge_base_dir or default_knowledge_base_dir(), include_synthetic=False)


def _make_plan(
    dataset: ValidatedDataset,
    plans: dict[str, tuple[RecordPlan, ...]],
    *,
    dry_run: bool,
) -> ImportPlan:
    discovered = {
        "schemes": len(dataset.raw_schemes),
        "sources": len(dataset.raw_sources),
        "eligibility_rules": len(dataset.raw_rules),
    }
    return ImportPlan(discovered=discovered, validated=discovered, records=plans, dry_run=dry_run)


def _calculate_plans(dataset: ValidatedDataset, session: Session) -> dict[str, tuple[RecordPlan, ...]]:
    schemes = _list_all(SchemeRepository(session))
    sources = _list_all(SourceRepository(session))
    rules = _list_all(EligibilityRuleRepository(session))
    return {
        "schemes": _classify(dataset.schemes, schemes, "scheme_id"),
        "sources": _classify(dataset.sources, sources, "source_id"),
        "eligibility_rules": _classify(dataset.rules, rules, "rule_id"),
    }


def apply_import(
    knowledge_base_dir: Path | None = None,
    *,
    database_url: str | None = None,
) -> ImportPlan:
    """Validate, re-plan and apply all production records in one transaction."""
    dataset = _load_production_dataset(knowledge_base_dir)
    database_url = database_url or get_settings().database_url
    _check_database(database_url)

    engine = _create_apply_engine(database_url)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    try:
        with factory() as session:
            try:
                # This is the single caller-owned transaction for the whole import.
                with session.begin():
                    plans = _calculate_plans(dataset, session)
                    repositories = {
                        "schemes": SchemeRepository(session),
                        "sources": SourceRepository(session),
                        "eligibility_rules": EligibilityRuleRepository(session),
                    }
                    records = {
                        "schemes": dataset.schemes,
                        "sources": dataset.sources,
                        "eligibility_rules": dataset.rules,
                    }
                    for kind in ("schemes", "sources", "eligibility_rules"):
                        repository = repositories[kind]
                        for item in plans[kind]:
                            if item.action == "unchanged":
                                continue
                            record = records[kind][item.record_id]
                            if item.action == "create":
                                repository.create(record)
                            else:
                                repository.update(record)
            except Exception as exc:
                if isinstance(exc, (ValueError, PersistenceError)):
                    detail = str(exc)
                elif isinstance(exc, OperationalError) and _is_sqlite_busy(exc):
                    detail = "database is busy or locked; retry the import"
                elif isinstance(exc, SQLAlchemyError):
                    detail = "database operation failed"
                else:
                    detail = "an unexpected import operation failed"
                raise ImportApplyError(
                    "Apply failed; the transaction was rolled back and no partial import was retained: "
                    f"{detail}"
                ) from exc
        # Reaching this point means the transaction context committed.
        return _make_plan(dataset, plans, dry_run=False)
    finally:
        engine.dispose()
