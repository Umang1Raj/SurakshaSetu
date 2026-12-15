"""Controlled, dry-run-by-default promotion CLI for moving approved schemes from research DB to normal DB."""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import EligibilityRuleORM, SchemeORM, SourceORM
from app.db.policy_review_models import PolicyAttestationORM, PolicyReviewSubmissionORM
from app.db.repositories import EligibilityRuleRepository, SchemeRepository, SourceRepository
from app.db.session import create_engine_for_url
from app.schemas.knowledge_base import (
    CriterionDisposition,
    EligibilityRuleRecord,
    InventoryStatus,
    RuleVerificationStatus,
    SchemeRecord,
    SchemeVerificationStatus,
    SourceRecord,
    SourceVerificationStatus,
)


@dataclass(frozen=True)
class PreflightResult:
    scheme_id: str
    passed: bool
    blockers: tuple[str, ...]
    scheme: SchemeRecord | None
    sources: tuple[SourceRecord, ...]
    rules: tuple[EligibilityRuleRecord, ...]
    attestation_ids: tuple[str, ...]


def _sqlite_path_from_url(database_url: str) -> Path:
    if not database_url.startswith("sqlite:///"):
        raise ValueError("Only sqlite:/// URLs are supported for snapshot backups.")
    raw = database_url[len("sqlite:///") :]
    return Path(raw)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def create_sqlite_backup(
    target_db_url: str,
    backup_dir: Path,
    selected_record_ids: Sequence[str],
    source_db_url: str,
) -> tuple[Path, Path, str]:
    """Create a consistent SQLite snapshot using sqlite3.Connection.backup(), verify integrity, and write manifest."""
    target_path = _sqlite_path_from_url(target_db_url)
    if not target_path.exists():
        raise FileNotFoundError(f"Target database does not exist: {target_path}")

    backup_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    backup_path = backup_dir / f"{target_path.stem}.{ts}.backup.db"
    manifest_path = backup_dir / f"{target_path.stem}.{ts}.manifest.json"

    with sqlite3.connect(target_path) as src_conn, sqlite3.connect(backup_path) as dst_conn:
        src_conn.backup(dst_conn)
        integrity = dst_conn.execute("PRAGMA integrity_check").fetchone()
        if not integrity or integrity[0] != "ok":
            raise RuntimeError(f"Backup integrity check failed: {integrity}")

    digest = _sha256_file(backup_path)
    manifest = {
        "created_at": datetime.now(UTC).isoformat(),
        "source_database": str(_sqlite_path_from_url(source_db_url)),
        "target_database": str(target_path),
        "backup_file": str(backup_path),
        "backup_sha256": digest,
        "integrity_check": "ok",
        "selected_record_ids": list(selected_record_ids),
    }
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return backup_path, manifest_path, digest


def restore_sqlite_backup(
    backup_path: Path,
    target_db_url: str,
    *,
    force: bool = False,
) -> dict[str, str]:
    """Safely restore a verified SQLite backup without silently overwriting a newer DB."""
    if not backup_path.exists():
        raise FileNotFoundError(f"Backup file not found: {backup_path}")
    target_path = _sqlite_path_from_url(target_db_url)

    with sqlite3.connect(backup_path) as check_conn:
        integrity = check_conn.execute("PRAGMA integrity_check").fetchone()
        if not integrity or integrity[0] != "ok":
            raise RuntimeError(f"Backup integrity check failed: {integrity}")

    if target_path.exists() and not force:
        if target_path.stat().st_mtime > backup_path.stat().st_mtime:
            raise RuntimeError(
                "Target database is newer than the backup. Pass --force explicitly to overwrite."
            )

    with sqlite3.connect(backup_path) as src_conn, sqlite3.connect(target_path) as dst_conn:
        src_conn.backup(dst_conn)
        integrity_after = dst_conn.execute("PRAGMA integrity_check").fetchone()
        if not integrity_after or integrity_after[0] != "ok":
            raise RuntimeError(f"Restored database failed integrity check: {integrity_after}")

    return {
        "restored_from": str(backup_path),
        "target_database": str(target_path),
        "backup_sha256": _sha256_file(backup_path),
        "integrity_check": "ok",
    }


def run_preflight(
    source_session: Session,
    target_session: Session,
    scheme_id: str,
    *,
    today: date | None = None,
) -> PreflightResult:
    """Validate all canonical verification, source, rule, validity, and attestation requirements."""
    blockers: list[str] = []
    check_date = today or datetime.now(UTC).date()

    scheme = SchemeRepository(source_session).get(scheme_id)
    if scheme is None:
        return PreflightResult(
            scheme_id=scheme_id,
            passed=False,
            blockers=(f"Scheme {scheme_id} not found in research database.",),
            scheme=None,
            sources=(),
            rules=(),
            attestation_ids=(),
        )

    if SchemeRepository(target_session).get(scheme_id) is not None:
        blockers.append(f"Scheme {scheme_id} already exists in target normal database.")

    if scheme.verification_status != SchemeVerificationStatus.REVIEWED:
        blockers.append(
            f"Scheme verification_status is '{scheme.verification_status.value}', expected 'reviewed'."
        )
    if scheme.last_verified_at is None or not scheme.reviewed_by:
        blockers.append("Scheme is missing last_verified_at or reviewed_by human review metadata.")

    if scheme.validity.effective_until is not None and scheme.validity.effective_until < check_date:
        blockers.append(f"Scheme expired on {scheme.validity.effective_until.isoformat()}.")

    if scheme.policy_inventory.scheme_wide.status != InventoryStatus.COMPLETE:
        blockers.append("Scheme policy_inventory.scheme_wide status is incomplete.")
    all_criteria = list(scheme.policy_inventory.scheme_wide.criteria)
    for vertical_inv in scheme.policy_inventory.verticals.values():
        all_criteria.extend(vertical_inv.criteria)
    if any(c.disposition == CriterionDisposition.UNRESOLVED for c in all_criteria):
        blockers.append("Scheme has unresolved policy inventory criteria.")

    # Collect all referenced source_ids
    req_source_ids = set(scheme.source_ids)
    for b in scheme.benefits:
        req_source_ids.update(b.source_ids)
    for d in scheme.required_documents:
        req_source_ids.update(d.source_ids)
    for s in scheme.application_steps:
        req_source_ids.update(s.source_ids)

    rule_repo = EligibilityRuleRepository(source_session)
    rules: list[EligibilityRuleRecord] = []
    for rid in scheme.eligibility_rule_ids:
        rule = rule_repo.get(rid)
        if rule is None:
            blockers.append(f"Linked eligibility rule {rid} is missing.")
            continue
        rules.append(rule)
        req_source_ids.update(rule.source_ids)
        if rule.verification_status != RuleVerificationStatus.REVIEWED:
            blockers.append(
                f"Eligibility rule {rid} verification_status is '{rule.verification_status.value}', expected 'reviewed'."
            )
        if rule.effective_until is not None and rule.effective_until < check_date:
            blockers.append(f"Eligibility rule {rid} expired on {rule.effective_until.isoformat()}.")

    src_repo = SourceRepository(source_session)
    sources: list[SourceRecord] = []
    for sid in sorted(req_source_ids):
        src = src_repo.get(sid)
        if src is None:
            blockers.append(f"Required source {sid} is missing.")
            continue
        sources.append(src)
        if src.verification_status != SourceVerificationStatus.VERIFIED:
            blockers.append(
                f"Source {sid} verification_status is '{src.verification_status.value}', expected 'verified'."
            )
        if src.effective_until is not None and src.effective_until < check_date:
            blockers.append(f"Source {sid} expired on {src.effective_until.isoformat()}.")

    attestations = source_session.scalars(
        select(PolicyAttestationORM)
        .where(PolicyAttestationORM.scheme_id == scheme_id)
        .where(PolicyAttestationORM.is_active.is_(True))
        .where(PolicyAttestationORM.invalidated_at.is_(None))
    ).all()
    if not attestations:
        blockers.append(f"No active human-approved PolicyAttestation exists for {scheme_id}.")

    return PreflightResult(
        scheme_id=scheme_id,
        passed=len(blockers) == 0,
        blockers=tuple(blockers),
        scheme=scheme,
        sources=tuple(sources),
        rules=tuple(rules),
        attestation_ids=tuple(a.attestation_id for a in attestations),
    )


def promote_records(
    *,
    source_db_url: str,
    target_db_url: str,
    record_ids: Sequence[str],
    apply: bool = False,
    backup_dir: Path | None = None,
) -> dict[str, object]:
    """Run preflight on selected record IDs and optionally apply transactional promotion after SQLite backup."""
    if not record_ids:
        raise ValueError("At least one --record-id must be specified.")

    src_engine = create_engine_for_url(source_db_url)
    dst_engine = create_engine_for_url(target_db_url)
    SrcSession = sessionmaker(bind=src_engine, autoflush=False, expire_on_commit=False)
    DstSession = sessionmaker(bind=dst_engine, autoflush=False, expire_on_commit=False)

    try:
        with SrcSession() as src_session, DstSession() as dst_session:
            preflights = [run_preflight(src_session, dst_session, rid) for rid in record_ids]

        all_passed = all(p.passed for p in preflights)
        report: dict[str, object] = {
            "mode": "apply" if apply else "dry_run",
            "source_db": source_db_url,
            "target_db": target_db_url,
            "all_passed": all_passed,
            "results": [
                {
                    "scheme_id": p.scheme_id,
                    "passed": p.passed,
                    "blockers": list(p.blockers),
                    "sources": [s.source_id for s in p.sources],
                    "rules": [r.rule_id for r in p.rules],
                    "attestations": list(p.attestation_ids),
                }
                for p in preflights
            ],
        }

        if not apply or not all_passed:
            report["promoted"] = False
            return report

        b_dir = backup_dir or Path("backups")
        backup_path, manifest_path, digest = create_sqlite_backup(
            target_db_url, b_dir, record_ids, source_db_url
        )

        with SrcSession() as src_session, DstSession() as dst_session:
            with dst_session.begin():
                dst_src_repo = SourceRepository(dst_session)
                dst_scheme_repo = SchemeRepository(dst_session)
                dst_rule_repo = EligibilityRuleRepository(dst_session)

                for p in preflights:
                    assert p.scheme is not None
                    for src in p.sources:
                        if dst_src_repo.get(src.source_id) is None:
                            dst_src_repo.create(src)
                    dst_scheme_repo.create(p.scheme)
                    for rule in p.rules:
                        if dst_rule_repo.get(rule.rule_id) is None:
                            dst_rule_repo.create(rule)
                    for att_id in p.attestation_ids:
                        att = src_session.get(PolicyAttestationORM, att_id)
                        if att is not None and dst_session.get(PolicyAttestationORM, att_id) is None:
                            sub = src_session.get(PolicyReviewSubmissionORM, att.submission_id)
                            if sub is not None and dst_session.get(PolicyReviewSubmissionORM, sub.submission_id) is None:
                                dst_session.add(
                                    PolicyReviewSubmissionORM(
                                        submission_id=sub.submission_id,
                                        scheme_id=sub.scheme_id,
                                        policy_version=sub.policy_version,
                                        scope=sub.scope,
                                        state=sub.state,
                                        author_subject_id=sub.author_subject_id,
                                        author_issuer=sub.author_issuer,
                                        assigned_reviewer_subject_id=sub.assigned_reviewer_subject_id,
                                        policy_digest=sub.policy_digest,
                                        source_digests=sub.source_digests,
                                        rule_digests=sub.rule_digests,
                                        inventory_payload=sub.inventory_payload,
                                        unresolved_count=sub.unresolved_count,
                                        created_at=sub.created_at,
                                        updated_at=sub.updated_at,
                                    )
                                )
                                dst_session.flush()
                            dst_session.add(
                                PolicyAttestationORM(
                                    attestation_id=att.attestation_id,
                                    submission_id=att.submission_id,
                                    scheme_id=att.scheme_id,
                                    policy_version=att.policy_version,
                                    scope=att.scope,
                                    policy_digest=att.policy_digest,
                                    source_digests=att.source_digests,
                                    rule_digests=att.rule_digests,
                                    criteria_snapshot=att.criteria_snapshot,
                                    reviewer_subject_id=att.reviewer_subject_id,
                                    approver_subject_id=att.approver_subject_id,
                                    approved_at=att.approved_at,
                                    attested_at=att.attested_at,
                                    is_active=att.is_active,
                                    invalidated_at=att.invalidated_at,
                                    invalidation_reason=att.invalidation_reason,
                                )
                            )

        report["promoted"] = True
        report["backup_file"] = str(backup_path)
        report["manifest_file"] = str(manifest_path)
        report["backup_sha256"] = digest
        return report
    finally:
        src_engine.dispose()
        dst_engine.dispose()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Safely promote human-approved schemes from research DB to normal DB."
    )
    parser.add_argument("--source-db", default="sqlite:///surakshasetu_researched.db")
    parser.add_argument("--target-db", default="sqlite:///surakshaSetu.db")
    parser.add_argument("--record-id", action="append", default=[], help="Scheme ID to promote.")
    parser.add_argument("--dry-run", action="store_true", help="Run preflight only (default).")
    parser.add_argument("--apply", action="store_true", help="Backup target DB and apply promotion.")
    parser.add_argument("--backup-dir", default="backups")
    parser.add_argument("--restore-from-backup", help="Restore target DB from a backup file.")
    parser.add_argument("--force", action="store_true", help="Allow overwriting a newer DB on restore.")
    args = parser.parse_args(argv)

    if args.restore_from_backup:
        res = restore_sqlite_backup(
            Path(args.restore_from_backup), args.target_db, force=args.force
        )
        print(json.dumps(res, indent=2))
        return 0

    if not args.record_id:
        parser.error("At least one --record-id is required unless --restore-from-backup is used.")

    apply_mode = bool(args.apply and not args.dry_run)
    report = promote_records(
        source_db_url=args.source_db,
        target_db_url=args.target_db,
        record_ids=args.record_id,
        apply=apply_mode,
        backup_dir=Path(args.backup_dir),
    )
    print(json.dumps(report, indent=2))
    if apply_mode and not report.get("promoted"):
        return 1
    if not report.get("all_passed"):
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
