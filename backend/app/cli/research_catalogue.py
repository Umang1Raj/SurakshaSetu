"""Idempotent CLI to seed research-pilot records into an isolated research SQLite DB."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.repositories import SchemeRepository, SourceRepository
from app.schemas.knowledge_base import SchemeRecord, SourceRecord


def seed_research_catalogue(database_url: str, research_dir: Path) -> dict[str, int]:
    """Validate and idempotently import research-pilot sources and schemes."""
    engine = create_engine(database_url, future=True)
    counts = {"inserted": 0, "skipped": 0, "rejected": 0}

    with Session(engine) as session:
        src_repo = SourceRepository(session)
        sch_repo = SchemeRepository(session)

        for path in sorted((research_dir / "sources").glob("*.json")):
            try:
                record = SourceRecord.model_validate_json(path.read_text(encoding="utf-8"))
            except ValidationError:
                counts["rejected"] += 1
                continue
            if src_repo.get(record.source_id) is not None:
                counts["skipped"] += 1
                continue
            src_repo.create(record)
            counts["inserted"] += 1

        for path in sorted((research_dir / "schemes").glob("*.json")):
            try:
                record = SchemeRecord.model_validate_json(path.read_text(encoding="utf-8"))
            except ValidationError:
                counts["rejected"] += 1
                continue
            if sch_repo.get(record.scheme_id) is not None:
                counts["skipped"] += 1
                continue
            sch_repo.create(record)
            counts["inserted"] += 1

        session.commit()

    return counts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Seed isolated research catalogue.")
    parser.add_argument("--database-url", required=True)
    parser.add_argument("--research-dir", type=Path, default=Path("../knowledge-base/research-pilot"))
    args = parser.parse_args(argv)
    counts = seed_research_catalogue(args.database_url, args.research_dir)
    print(f"Research catalogue seed complete: inserted={counts['inserted']} skipped={counts['skipped']} rejected={counts['rejected']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
