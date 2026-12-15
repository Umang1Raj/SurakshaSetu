"""Tests for safe research-to-normal promotion workflow, SQLite backups, and restoration."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.orm import sessionmaker

from app.cli.promote_research import promote_records, restore_sqlite_backup
from app.cli.research_catalogue import seed_research_catalogue
from app.db.policy_review_models import PolicyAttestationORM, PolicyReviewSubmissionORM
from app.db.repositories import SchemeRepository, SourceRepository
from app.db.session import create_engine_for_url
from app.schemas.knowledge_base import SchemeRecord, SourceRecord


def _upgrade_db(db_url: str) -> None:
    alembic_cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    alembic_cfg.attributes["database_url"] = db_url
    command.upgrade(alembic_cfg, "head")


def test_promotion_rejects_unverified_research_records(tmp_path: Path) -> None:
    src_url = f"sqlite:///{(tmp_path / 'research.db').as_posix()}"
    dst_url = f"sqlite:///{(tmp_path / 'normal.db').as_posix()}"
    _upgrade_db(src_url)
    _upgrade_db(dst_url)
    seed_research_catalogue(src_url, Path(__file__).resolve().parents[2] / "knowledge-base" / "research-pilot")

    dry = promote_records(
        source_db_url=src_url,
        target_db_url=dst_url,
        record_ids=["SCH-IN-PMUY-0001"],
        apply=False,
        backup_dir=tmp_path / "backups",
    )
    assert dry["all_passed"] is False
    assert dry["promoted"] is False
    assert dry["results"][0]["blockers"]

    applied = promote_records(
        source_db_url=src_url,
        target_db_url=dst_url,
        record_ids=["SCH-IN-PMUY-0001"],
        apply=True,
        backup_dir=tmp_path / "backups",
    )
    assert applied["all_passed"] is False
    assert applied["promoted"] is False
    assert not (tmp_path / "backups").exists()


def test_promotion_applies_approved_record_with_backup_and_restore(tmp_path: Path) -> None:
    src_path = tmp_path / "research.db"
    dst_path = tmp_path / "normal.db"
    src_url = f"sqlite:///{src_path.as_posix()}"
    dst_url = f"sqlite:///{dst_path.as_posix()}"
    _upgrade_db(src_url)
    _upgrade_db(dst_url)

    src_engine = create_engine_for_url(src_url)
    SrcSession = sessionmaker(bind=src_engine, autoflush=False, expire_on_commit=False)
    now = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)

    source_rec = SourceRecord.model_validate({
        "source_id": "SRC-TEST-VERIFIED-001",
        "title": "Verified Test Order",
        "url": "https://example.gov.in/order",
        "publisher": "Test Ministry",
        "source_type": "government_order",
        "jurisdiction": {"level": "central", "name": "India", "state_or_ut_code": None},
        "language": "en",
        "published_at": "2026-01-01",
        "retrieved_at": "2026-12-01T00:00:00Z",
        "last_checked_at": "2026-12-15T00:00:00Z",
        "effective_from": "2026-01-01",
        "effective_until": None,
        "evidence_location": "Section 1",
        "verification_status": "verified",
        "reviewed_at": "2026-12-15T00:00:00Z",
        "reviewed_by": "approver@example.gov.in",
        "review_notes": "Approved test source",
        "supersedes_source_ids": [],
    })
    scheme_rec = SchemeRecord.model_validate({
        "scheme_id": "SCH-TEST-APPROVED-001",
        "name": "Approved Test Scheme",
        "official_name": "Approved Test Scheme",
        "translations": {},
        "jurisdiction": {"level": "central", "name": "India", "state_or_ut_code": None},
        "categories": ["food_security"],
        "summary": "Approved test summary.",
        "benefits": [],
        "eligibility_rule_ids": [],
        "policy_inventory": {"scheme_wide": {"status": "complete", "version": 1, "criteria": [], "attestation_history": []}},
        "required_documents": [],
        "application_steps": [],
        "official_portal_url": "https://example.gov.in/apply",
        "validity": {"effective_from": "2026-01-01", "effective_until": None, "last_application_date": None},
        "source_ids": ["SRC-TEST-VERIFIED-001"],
        "verification_status": "reviewed",
        "last_verified_at": "2026-12-15T00:00:00Z",
        "reviewed_by": "approver@example.gov.in",
        "record_version": 1,
        "notes": "Approved test scheme",
    })

    with SrcSession() as session:
        with session.begin():
            SourceRepository(session).create(source_rec)
            SchemeRepository(session).create(scheme_rec)
            session.add(PolicyReviewSubmissionORM(
                submission_id="SUB-001",
                scheme_id="SCH-TEST-APPROVED-001",
                policy_version=1,
                scope="scheme_wide",
                state="approved",
                author_subject_id="author-1",
                author_issuer="https://idp.example.gov.in",
                assigned_reviewer_subject_id="reviewer-1",
                policy_digest="a" * 64,
                source_digests={"SRC-TEST-VERIFIED-001": "b" * 64},
                rule_digests={},
                inventory_payload={},
                unresolved_count=0,
                created_at=now,
                updated_at=now,
            ))
            session.flush()
            session.add(PolicyAttestationORM(
                attestation_id="ATT-001",
                submission_id="SUB-001",
                scheme_id="SCH-TEST-APPROVED-001",
                policy_version=1,
                scope="scheme_wide",
                policy_digest="a" * 64,
                source_digests={"SRC-TEST-VERIFIED-001": "b" * 64},
                rule_digests={},
                criteria_snapshot=[],
                reviewer_subject_id="reviewer-1",
                approver_subject_id="approver-1",
                approved_at=now,
                attested_at=now,
                is_active=True,
                invalidated_at=None,
                invalidation_reason=None,
            ))
    src_engine.dispose()

    backup_dir = tmp_path / "backups"
    applied = promote_records(
        source_db_url=src_url,
        target_db_url=dst_url,
        record_ids=["SCH-TEST-APPROVED-001"],
        apply=True,
        backup_dir=backup_dir,
    )
    assert applied["all_passed"] is True
    assert applied["promoted"] is True
    backup_file = Path(str(applied["backup_file"]))
    manifest_file = Path(str(applied["manifest_file"]))
    assert backup_file.exists()
    assert manifest_file.exists()
    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    assert manifest["integrity_check"] == "ok"
    assert manifest["selected_record_ids"] == ["SCH-TEST-APPROVED-001"]

    # Verify promoted into normal.db
    dst_engine = create_engine_for_url(dst_url)
    DstSession = sessionmaker(bind=dst_engine)
    with DstSession() as session:
        assert SchemeRepository(session).get("SCH-TEST-APPROVED-001") is not None
        assert SourceRepository(session).get("SRC-TEST-VERIFIED-001") is not None
    dst_engine.dispose()

    # Safe restore refuses without --force when target is newer, succeeds with --force
    with pytest.raises(RuntimeError, match="newer than the backup"):
        restore_sqlite_backup(backup_file, dst_url, force=False)
    restored = restore_sqlite_backup(backup_file, dst_url, force=True)
    assert restored["integrity_check"] == "ok"

    # After restoring pre-promotion snapshot, SCH-TEST-APPROVED-001 is gone
    with sqlite3.connect(dst_path) as conn:
        count = conn.execute("SELECT count(*) FROM schemes WHERE scheme_id='SCH-TEST-APPROVED-001'").fetchone()[0]
        assert count == 0
