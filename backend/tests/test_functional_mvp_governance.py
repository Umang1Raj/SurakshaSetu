"""Tests for policy readiness, geographic coverage approval, and town notification ingestion."""

from __future__ import annotations

from datetime import date, datetime, timezone
from hashlib import sha256
import pathlib

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.reviewer_auth import ReviewerPrincipal, ReviewerRole
from app.db.policy_review_repository import PolicyReviewRepository
from app.db.session import create_engine_for_url, get_db_session
from app.main import create_app
from app.schemas.geography import GeographicSourceMetadata, GeographicVerificationStatus
from app.services.geography_ingestion import PmayDatasetKind, ingest_pmay_rows_to_db
from app.services.policy_readiness import assess_scheme_readiness
from app.services.town_notifications import TownNotificationRecord, ingest_town_notifications
from tests.pmay_synthetic_fixtures import make_synthetic_pmay_bundle


BACKEND_DIR = pathlib.Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)


class _StaticProvider:
    def __init__(self, principal: ReviewerPrincipal | None) -> None:
        self.principal = principal

    def resolve_principal(self, request):
        return self.principal


def _setup_session_factory(tmp_path: pathlib.Path) -> sessionmaker[Session]:
    db_url = f"sqlite:///{tmp_path / 'mvp_gov.db'}"
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.attributes["database_url"] = db_url
    command.upgrade(cfg, "head")
    engine = create_engine_for_url(db_url)
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def test_policy_readiness_reports_incomplete_pmay_accurately() -> None:
    scheme, rules, sources = make_synthetic_pmay_bundle()
    report = assess_scheme_readiness(scheme, rules, sources)
    assert report.scheme_id == "SCH-IN-PMAYU2-0001"
    assert report.ready_for_authoritative_evaluation is False
    assert report.verified_source_count == 0
    assert report.reviewed_rule_count == 0
    assert all(not s.ready_for_authoritative_evaluation for s in report.scopes)


def test_geographic_coverage_approval_requires_approver_and_records_audit(tmp_path: pathlib.Path) -> None:
    session_factory = _setup_session_factory(tmp_path)
    with session_factory() as session:
        meta = GeographicSourceMetadata(
            source_id="SRC-GOV-GEO",
            source_url="https://pmay-urban.gov.in/uploads/planning-developments/stat.xlsx",
            retrieved_at=NOW,
            data_version=1,
            source_digest=sha256(b"geo").hexdigest(),
            verification_status=GeographicVerificationStatus.UNVERIFIED,
            last_checked_at=NOW,
        )
        ingest_pmay_rows_to_db(
            session,
            [{"State": "StateA", "State Code": "10", "District Code": "101", "District Name": "North", "Town Code": "800010", "Town  Name": "Rampur"}],
            dataset_kind=PmayDatasetKind.STATUTORY_TOWNS,
            metadata=meta,
        )
        session.commit()

    app = create_app(Settings(_env_file=None, environment="test"))

    def _override_db():
        with session_factory() as s:
            yield s

    app.dependency_overrides[get_db_session] = _override_db
    client = TestClient(app)

    # Unauthenticated -> 401
    assert client.post(
        "/api/v1/admin/policy-review/geography-versions/SRC-GOV-GEO:v1/coverage-approval",
        json={"approve": True, "coverage_complete": True, "includes_subsequent_notifications": True, "evidence_references": ["DOC-1"], "rationale": "ok"},
    ).status_code == 401

    # POLICY_AUTHOR -> 403
    app.state.reviewer_identity_provider = _StaticProvider(
        ReviewerPrincipal("author-1", "https://idp.test", frozenset({ReviewerRole.POLICY_AUTHOR}), frozenset({"*"}), NOW, is_test_identity=True)
    )
    assert client.post(
        "/api/v1/admin/policy-review/geography-versions/SRC-GOV-GEO:v1/coverage-approval",
        json={"approve": True, "coverage_complete": True, "includes_subsequent_notifications": True, "evidence_references": ["DOC-1"], "rationale": "ok"},
    ).status_code == 403

    # POLICY_APPROVER -> 200 + audit event
    app.state.reviewer_identity_provider = _StaticProvider(
        ReviewerPrincipal("approver-1", "https://idp.test", frozenset({ReviewerRole.POLICY_APPROVER}), frozenset({"*"}), NOW, is_test_identity=True)
    )
    resp = client.post(
        "/api/v1/admin/policy-review/geography-versions/SRC-GOV-GEO:v1/coverage-approval",
        json={"approve": True, "coverage_complete": True, "includes_subsequent_notifications": True, "evidence_references": ["DOC-1"], "rationale": "Verified"},
    )
    assert resp.status_code == 200
    assert resp.json()["coverage_complete"] is True
    with session_factory() as session:
        events = PolicyReviewRepository(session).list_audit_events(entity_type="geographic_dataset_version")
        assert len(events) == 1
        assert events[0].action == "approve_geographic_coverage"


def test_town_notification_ingestion_deduplicates_and_stays_unverified() -> None:
    n1 = TownNotificationRecord(
        notification_number="UDD-2025-01",
        issuing_authority="State Urban Development Dept",
        state_or_ut="Karnataka",
        publication_date=date(2025, 2, 1),
        effective_date=date(2025, 2, 1),
        town_name="New Town",
        census_code="900001",
        source_url="https://example.invalid/notif.pdf",
        document_digest="a" * 64,
        review_status="reviewed",
        verification_status=GeographicVerificationStatus.VERIFIED,
    )
    accepted, summary = ingest_town_notifications([n1, n1])
    assert summary.total_received == 2
    assert summary.accepted_count == 1
    assert summary.duplicate_count == 1
    assert accepted[0].verification_status is GeographicVerificationStatus.UNVERIFIED
    assert accepted[0].review_status == "unreviewed"
