"""Validate or explicitly seed the reviewed jurisdiction reference roster."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from urllib.parse import unquote

from sqlalchemy import inspect
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.db.session import get_engine, get_session_factory
from app.services.registry_service import (
    RegistryConflict,
    RegistryValidationError,
    check_jurisdiction_seed,
    load_jurisdiction_reference_data,
    seed_jurisdictions,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--check", action="store_true", help="validate seed data and existing identities without writing (default)")
    modes.add_argument("--apply", action="store_true", help="insert missing jurisdictions and audit events")
    args = parser.parse_args()

    try:
        _metadata, records = load_jurisdiction_reference_data()
        url = make_url(get_settings().database_url)
        if url.drivername.startswith("sqlite") and url.database not in (None, ":memory:") and not str(url.database).startswith("file:"):
            database_path = Path(unquote(str(url.database))).expanduser()
            if not database_path.is_absolute():
                database_path = Path.cwd() / database_path
            if not database_path.exists():
                raise RegistryValidationError("Configured SQLite database does not exist; run migrations before checking or seeding.")
        required_tables = {"jurisdictions", "registry_change_events"}
        existing_tables = set(inspect(get_engine()).get_table_names())
        if not required_tables.issubset(existing_tables):
            raise RegistryValidationError("Registry tables are missing; run `alembic upgrade head` before seeding.")
        session = get_session_factory()()
        try:
            if args.apply:
                with session.begin():
                    inserted = seed_jurisdictions(session, records, actor_id="reference-seed")
                print(f"Jurisdiction seed applied: {inserted} inserted; {len(records) - inserted} already present.")
            else:
                check_jurisdiction_seed(session, records)
                print(f"Jurisdiction seed check passed: {len(records)} records; no database changes made.")
        finally:
            session.close()
        return 0
    except (RegistryConflict, RegistryValidationError) as exc:
        print(f"Jurisdiction seed failed: {exc}", file=sys.stderr)
        return 1
    except SQLAlchemyError:
        print("Jurisdiction seed failed: database operation could not be completed.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
