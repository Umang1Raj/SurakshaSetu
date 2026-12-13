"""Controlled CLI for PMAY-U 2.0 geographic dataset administration."""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import pathlib
import sys
from typing import Sequence

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.geography_repository import GeographicRepository
from app.db.session import create_engine_for_url
from app.schemas.geography import (
    AddressProvenance,
    GeographicLookupRequest,
    GeographicSourceMetadata,
    GeographicVerificationStatus,
)
from app.services.geography_ingestion import (
    PmayDatasetKind,
    ingest_lgd_ulb_rows_to_db,
    ingest_pmay_rows,
    ingest_pmay_xlsx_to_db,
    read_xlsx_rows,
)
from app.services.geography_lookup import lookup_pmay_geography_from_db


MAX_IMPORT_FILE_BYTES = 50 * 1024 * 1024  # 50 MiB safety cap


def validate_safe_file_path(
    raw_path: str,
    *,
    allowed_root: pathlib.Path | None = None,
    max_bytes: int = MAX_IMPORT_FILE_BYTES,
) -> pathlib.Path:
    """Resolve and validate a user-supplied file path and size."""
    candidate = pathlib.Path(raw_path).expanduser().resolve()
    if allowed_root is not None:
        root_resolved = allowed_root.expanduser().resolve()
        if candidate != root_resolved and root_resolved not in candidate.parents:
            raise ValueError(f"Path {candidate} is outside allowed root {root_resolved}")
    if not candidate.exists() or not candidate.is_file():
        raise ValueError(f"File not found: {candidate}")
    size = candidate.stat().st_size
    if size <= 0:
        raise ValueError(f"File is empty: {candidate}")
    if size > max_bytes:
        raise ValueError(f"File exceeds maximum allowed size ({size} > {max_bytes} bytes)")
    return candidate


def _validate_columns(rows: list[dict[str, str]], kind: PmayDatasetKind | str) -> None:
    if not rows:
        raise ValueError("Workbook contains no data rows")
    headers = set(rows[0].keys())
    if kind == "lgd_ulb":
        if not ({"State Name"} & headers and ({"ULB Name", "Local Body Name"} & headers) and ({"ULB Code", "Local Body Code"} & headers)):
            raise ValueError(f"Missing required LGD ULB columns; found {sorted(headers)}")
        return
    has_state = bool({"State", "State Name"} & headers)
    has_locality = bool({"Village/Town Name", "Town Name", "Town  Name"} & headers)
    if not (has_state and has_locality):
        raise ValueError(f"Missing required PMAY columns; found {sorted(headers)}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="SurakshaSetu PMAY-U 2.0 Geographic Data Admin CLI")
    parser.add_argument("--database-url", default=None, help="SQLAlchemy database URL (defaults to configured settings)")
    parser.add_argument("--allowed-root", default=None, help="Optional directory root restriction for input files")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list-versions", help="List imported geographic dataset versions")

    inspect_p = sub.add_parser("inspect-version", help="Inspect a specific dataset version")
    inspect_p.add_argument("--source-id", required=True)
    inspect_p.add_argument("--version", type=int, required=True)

    val_p = sub.add_parser("validate", help="Validate an input workbook without importing (dry-run)")
    val_p.add_argument("--file", required=True)
    val_p.add_argument("--kind", required=True, choices=["statutory_towns", "planning_areas", "subsequent_notifications", "lgd_ulb"])
    val_p.add_argument("--source-id", required=True)
    val_p.add_argument("--source-url", required=True)
    val_p.add_argument("--sheet-name", default=None)
    val_p.add_argument("--expected-sha256", default=None)

    imp_p = sub.add_parser("import", help="Validate and import an official workbook into the database")
    imp_p.add_argument("--file", required=True)
    imp_p.add_argument("--kind", required=True, choices=["statutory_towns", "planning_areas", "subsequent_notifications", "lgd_ulb"])
    imp_p.add_argument("--source-id", required=True)
    imp_p.add_argument("--source-url", required=True)
    imp_p.add_argument("--source-title", default="PMAY Geographic Dataset")
    imp_p.add_argument("--sheet-name", default=None)
    imp_p.add_argument("--expected-sha256", default=None)
    imp_p.add_argument("--apply", action="store_true", help="Commit import to DB (without --apply, runs as dry-run)")

    cmp_p = sub.add_parser("compare-versions", help="Compare two versions of a dataset")
    cmp_p.add_argument("--source-id", required=True)
    cmp_p.add_argument("--v1", type=int, required=True)
    cmp_p.add_argument("--v2", type=int, required=True)

    rej_p = sub.add_parser("rejected-rows", help="Display rejected/unresolved rows for a dataset version")
    rej_p.add_argument("--source-id", required=True)
    rej_p.add_argument("--version", type=int, required=True)

    lkp_p = sub.add_parser("lookup", help="Run a sample geographic lookup against a dataset version")
    lkp_p.add_argument("--source-id", required=True)
    lkp_p.add_argument("--version", type=int, required=True)
    lkp_p.add_argument("--census-code", default=None)
    lkp_p.add_argument("--state-code", default=None)
    lkp_p.add_argument("--district-code", default=None)
    lkp_p.add_argument("--locality-name", default=None)
    lkp_p.add_argument("--pin-code", default=None)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    db_url = args.database_url or get_settings().database_url
    engine = create_engine_for_url(db_url)
    allowed_root = pathlib.Path(args.allowed_root) if args.allowed_root else None

    try:
        if args.command == "list-versions":
            with Session(engine) as session:
                repo = GeographicRepository(session)
                versions = repo.list_latest_versions()
                out = [
                    {
                        "source_id": v.source_id,
                        "data_version": v.data_version,
                        "dataset_classification": v.dataset_classification,
                        "imported_record_count": v.imported_record_count,
                        "rejected_record_count": v.rejected_record_count,
                        "source_verification_status": v.source_verification_status,
                        "source_sha256": v.source_sha256,
                    }
                    for v in versions
                ]
                print(json.dumps(out, indent=2))
            return 0

        if args.command == "inspect-version":
            with Session(engine) as session:
                ver = GeographicRepository(session).get_version(args.source_id, args.version)
                if ver is None:
                    print(f"Dataset version not found: {args.source_id} v{args.version}", file=sys.stderr)
                    return 1
                print(json.dumps({
                    "dataset_version_id": ver.dataset_version_id,
                    "source_id": ver.source_id,
                    "data_version": ver.data_version,
                    "source_sha256": ver.source_sha256,
                    "source_verification_status": ver.source_verification_status,
                    "validation_status": ver.validation_status,
                    "imported_record_count": ver.imported_record_count,
                    "rejected_record_count": ver.rejected_record_count,
                    "import_summary": ver.import_summary,
                }, indent=2))
            return 0

        if args.command in ("validate", "import"):
            path = validate_safe_file_path(args.file, allowed_root=allowed_root)
            computed_sha = sha256(path.read_bytes()).hexdigest()
            if args.expected_sha256 and args.expected_sha256.lower() != computed_sha:
                print(
                    f"SHA-256 mismatch: expected {args.expected_sha256}, computed {computed_sha}",
                    file=sys.stderr,
                )
                return 1
            rows = read_xlsx_rows(path, sheet_name=args.sheet_name)
            _validate_columns(rows, args.kind)
            now = datetime.now(timezone.utc)

            if args.command == "validate" or not args.apply:
                with Session(engine) as session:
                    repo = GeographicRepository(session)
                    next_ver = repo.next_version_number(args.source_id)
                    existing = repo.get_version_by_digest(args.source_id, computed_sha)
                if args.kind == "lgd_ulb":
                    print(json.dumps({
                        "mode": "dry_run",
                        "source_id": args.source_id,
                        "computed_sha256": computed_sha,
                        "total_rows_read": len(rows),
                        "would_create_version": None if existing else next_ver,
                        "idempotent_match": existing is not None,
                    }, indent=2))
                    return 0
                meta = GeographicSourceMetadata(
                    source_id=args.source_id,
                    source_url=args.source_url,
                    retrieved_at=now,
                    data_version=next_ver,
                    source_digest=computed_sha,
                    verification_status=GeographicVerificationStatus.UNVERIFIED,
                    last_checked_at=now,
                )
                _, summary = ingest_pmay_rows(
                    rows,
                    dataset_kind=PmayDatasetKind(args.kind),
                    metadata=meta,
                    store=None,
                )
                print(json.dumps({
                    "mode": "dry_run",
                    "would_create_version": None if existing else next_ver,
                    "idempotent_match": existing is not None,
                    "summary": summary.model_dump(mode="json"),
                }, indent=2))
                return 0

            with Session(engine) as session:
                try:
                    if args.kind == "lgd_ulb":
                        meta = GeographicSourceMetadata(
                            source_id=args.source_id,
                            source_title=args.source_title,
                            source_url=args.source_url,
                            retrieved_at=now,
                            data_version=1,
                            source_digest=computed_sha,
                            verification_status=GeographicVerificationStatus.UNVERIFIED,
                            last_checked_at=now,
                        )
                        _, summary = ingest_lgd_ulb_rows_to_db(session, rows, metadata=meta, imported_at=now)
                    else:
                        _, summary = ingest_pmay_xlsx_to_db(
                            session,
                            path,
                            dataset_kind=PmayDatasetKind(args.kind),
                            source_id=args.source_id,
                            source_url=args.source_url,
                            source_title=args.source_title,
                            retrieved_at=now,
                            last_checked_at=now,
                            sheet_name=args.sheet_name,
                            imported_at=now,
                        )
                    session.commit()
                except Exception:
                    session.rollback()
                    raise
                print(json.dumps({"mode": "apply", "summary": summary.model_dump(mode="json")}, indent=2))
            return 0

        if args.command == "compare-versions":
            with Session(engine) as session:
                repo = GeographicRepository(session)
                v1 = repo.get_version(args.source_id, args.v1)
                v2 = repo.get_version(args.source_id, args.v2)
                if v1 is None or v2 is None:
                    print("One or both dataset versions not found", file=sys.stderr)
                    return 1
                k1 = {r.record_key for r in v1.records}
                k2 = {r.record_key for r in v2.records}
                print(json.dumps({
                    "source_id": args.source_id,
                    "v1": {"version": v1.data_version, "sha256": v1.source_sha256, "count": len(k1)},
                    "v2": {"version": v2.data_version, "sha256": v2.source_sha256, "count": len(k2)},
                    "added_keys": sorted(k2 - k1),
                    "removed_keys": sorted(k1 - k2),
                }, indent=2))
            return 0

        if args.command == "rejected-rows":
            with Session(engine) as session:
                ver = GeographicRepository(session).get_version(args.source_id, args.version)
                if ver is None:
                    print(f"Dataset version not found: {args.source_id} v{args.version}", file=sys.stderr)
                    return 1
                unresolved = [
                    {"record_key": r.record_key, "reason": r.unresolved_reason, "raw": r.raw_source_attributes}
                    for r in ver.records
                    if r.record_validation_status in ("unresolved", "conflicting")
                ]
                print(json.dumps({
                    "validation_errors": ver.import_summary.get("validation_errors", []),
                    "unresolved_or_conflicting_records": unresolved,
                }, indent=2))
            return 0

        if args.command == "lookup":
            with Session(engine) as session:
                req = GeographicLookupRequest(
                    census_code=args.census_code,
                    state_code=args.state_code,
                    district_code=args.district_code,
                    locality_name=args.locality_name,
                    pin_code=args.pin_code,
                    provenance=AddressProvenance.APPLICANT_SELF_DECLARED,
                )
                res = lookup_pmay_geography_from_db(
                    req,
                    session,
                    evaluated_at=datetime.now(timezone.utc),
                    max_source_age=timedelta(days=3650),
                    target_versions={args.source_id: args.version},
                )
                print(json.dumps(res.model_dump(mode="json"), indent=2))
            return 0
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
