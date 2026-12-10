"""Read-only import planning for the production knowledge base."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.db.repositories import EligibilityRuleRepository, SchemeRepository, SourceRepository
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
    readonly_url, _ = _check_database(database_url)
    dataset: ValidatedDataset = validate_dataset(
        knowledge_base_dir or default_knowledge_base_dir(), include_synthetic=False
    )

    # Tests may inject a sessionmaker bound to a temporary, migrated database.
    # CLI operation uses its own read-only SQLite engine.
    engine = None
    if session_factory is None:
        from sqlalchemy import create_engine

        engine = create_engine(readonly_url, connect_args={"uri": True, "check_same_thread": False})
        session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    try:
        with session_factory() as session:
            schemes = _list_all(SchemeRepository(session))
            sources = _list_all(SourceRepository(session))
            rules = _list_all(EligibilityRuleRepository(session))
            plans = {
                "schemes": _classify(dataset.schemes, schemes, "scheme_id"),
                "sources": _classify(dataset.sources, sources, "source_id"),
                "eligibility_rules": _classify(dataset.rules, rules, "rule_id"),
            }
    finally:
        if engine is not None:
            engine.dispose()

    discovered = {
        "schemes": len(dataset.raw_schemes),
        "sources": len(dataset.raw_sources),
        "eligibility_rules": len(dataset.raw_rules),
    }
    return ImportPlan(discovered=discovered, validated=discovered, records=plans)
