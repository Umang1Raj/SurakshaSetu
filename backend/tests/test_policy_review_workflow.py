"""Tests for reviewer identity, policy review workflow, attestation digests, and audit logging."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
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
from app.schemas.knowledge_base import (
    CriterionDisposition,
    EligibilityRuleRecord,
    PolicyClassification,
    PolicyCriterion,
    PolicyScope,
    RuleVerificationStatus,
    SchemeRecord,
    SchemeVerificationStatus,
    SourceRecord,
    SourceVerificationStatus,
)
from app.services.policy_review_service import (
    WorkflowState,
    assign_reviewer,
    attest_submission,
    decide_approval,
    record_review_decision,
    submit_policy_inventory,
)


BACKEND_DIR = pathlib.Path(__file__).resolve().parents[1]
REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
NOW = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)
MAX_AGE = timedelta(days=30)


class StaticTestIdentityProvider:
    def __init__(self, principal: ReviewerPrincipal | None) -> None:
        self.principal = principal

    def resolve_principal(self, request) -> ReviewerPrincipal | None:
        return self.principal


def _principal(
    subject: str,
    roles: set[ReviewerRole],
    *,
    scopes: set[str] | None = None,
    is_test: bool = True,
) -> ReviewerPrincipal:
    return ReviewerPrincipal(
        subject_id=subject,
        issuer="https://idp.test.local",
        roles=frozenset(roles),
        allowed_scopes=frozenset(scopes or {"scheme_wide"}),
        authenticated_at=NOW,
        request_id="req-test-1",
        is_test_identity=is_test,
    )


def _setup_session_factory(tmp_path: pathlib.Path) -> sessionmaker[Session]:
    db_url = f"sqlite:///{tmp_path / 'workflow.db'}"
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.attributes["database_url"] = db_url
    command.upgrade(cfg, "head")
    engine = create_engine_for_url(db_url)
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def _valid_bundle():
    scheme_raw = json.loads((REPO_ROOT / "knowledge-base/examples/synthetic/schemes/SCH-KA-0001.json").read_text())
    rule_raw = json.loads((REPO_ROOT / "knowledge-base/examples/synthetic/eligibility-rules/RULE-KA-0001.json").read_text())
    src_raw = json.loads((REPO_ROOT / "knowledge-base/examples/synthetic/sources/SRC-KA-0001.json").read_text())

    rule = EligibilityRuleRecord.model_validate(rule_raw).model_copy(
        update={"verification_status": RuleVerificationStatus.REVIEWED, "reviewed_at": NOW, "reviewed_by": "reviewer-1"}
    )
    src = SourceRecord.model_validate(src_raw).model_copy(
        update={"verification_status": SourceVerificationStatus.VERIFIED, "reviewed_at": NOW, "reviewed_by": "reviewer-1", "last_checked_at": NOW}
    )
    scheme = SchemeRecord.model_validate(scheme_raw).model_copy(
        update={
            "eligibility_rule_ids": [rule.rule_id],
            "source_ids": [src.source_id],
            "verification_status": SchemeVerificationStatus.REVIEWED,
            "last_verified_at": NOW,
            "reviewed_by": "reviewer-1",
        }
    )
    crit = PolicyCriterion(
        criterion_id=rule.criterion_id,
        classification=PolicyClassification.MANDATORY_ELIGIBILITY,
        disposition=CriterionDisposition.IMPLEMENTED,
        source_ids=[src.source_id],
        rule_ids=[rule.rule_id],
    )
    inv = scheme.policy_inventory.model_copy(
        update={"scheme_wide": scheme.policy_inventory.scheme_wide.model_copy(update={"criteria": [crit]})}
    )
    scheme = scheme.model_copy(update={"policy_inventory": inv})
    return scheme, [rule], [src]


def test_deny_by_default_and_role_scope_enforcement(tmp_path: pathlib.Path) -> None:
    session_factory = _setup_session_factory(tmp_path)
    app = create_app(Settings(environment="test"))

    def _override_db():
        with session_factory() as s:
            yield s

    app.dependency_overrides[get_db_session] = _override_db
    client = TestClient(app)

    # Unauthenticated request returns 401
    assert client.get("/api/v1/admin/policy-review/audit-events").status_code == 401

    # Read-only auditor can read audit-events (200) but cannot submit (403)
    app.state.reviewer_identity_provider = StaticTestIdentityProvider(
        _principal("auditor-1", {ReviewerRole.READ_ONLY_AUDITOR})
    )
    assert client.get("/api/v1/admin/policy-review/audit-events").status_code == 200
    scheme, rules, sources = _valid_bundle()
    resp = client.post(
        "/api/v1/admin/policy-review/submissions",
        json={
            "scheme": scheme.model_dump(mode="json"),
            "scope": "scheme_wide",
            "rules": [r.model_dump(mode="json") for r in rules],
            "sources": [s.model_dump(mode="json") for s in sources],
        },
    )
    assert resp.status_code == 403

    # Test identity rejected in production environment (403)
    prod_app = create_app(Settings(environment="production"))
    prod_app.dependency_overrides[get_db_session] = _override_db
    prod_app.state.reviewer_identity_provider = StaticTestIdentityProvider(
        _principal("auditor-1", {ReviewerRole.READ_ONLY_AUDITOR}, is_test=True)
    )
    prod_client = TestClient(prod_app)
    assert prod_client.get("/api/v1/admin/policy-review/audit-events").status_code == 403


def test_full_workflow_no_self_approval_digest_invalidation_and_pmay_rejection(tmp_path: pathlib.Path) -> None:
    session_factory = _setup_session_factory(tmp_path)
    scheme, rules, sources = _valid_bundle()
    author = _principal("author-1", {ReviewerRole.POLICY_AUTHOR})
    reviewer = _principal("reviewer-1", {ReviewerRole.POLICY_REVIEWER})
    approver = _principal("approver-1", {ReviewerRole.POLICY_APPROVER})

    with session_factory() as session:
        # 1. Submit
        sub = submit_policy_inventory(
            session,
            principal=author,
            scheme=scheme,
            scope=PolicyScope.SCHEME_WIDE,
            rules=rules,
            sources=sources,
            evaluated_at=NOW,
            max_source_age=MAX_AGE,
        )
        assert sub.state == WorkflowState.SUBMITTED_FOR_REVIEW.value

        # 2. Author cannot be assigned as reviewer
        with pytest.raises(ValueError, match="Author cannot be assigned"):
            assign_reviewer(session, principal=reviewer, submission_id=sub.submission_id, reviewer_subject_id="author-1")

        assign_reviewer(session, principal=reviewer, submission_id=sub.submission_id, reviewer_subject_id="reviewer-1")
        assert sub.state == WorkflowState.UNDER_REVIEW.value

        # 3. Author cannot review own submission
        with pytest.raises(ValueError, match="Author cannot review"):
            record_review_decision(
                session,
                principal=_principal("author-1", {ReviewerRole.POLICY_REVIEWER}),
                submission_id=sub.submission_id,
                decision="recommend_approval",
                evidence_references=["SRC-KA-0001"],
                comments="self",
            )

        record_review_decision(
            session,
            principal=reviewer,
            submission_id=sub.submission_id,
            decision="recommend_approval",
            evidence_references=["SRC-KA-0001"],
            comments="Verified against source",
        )

        # 4. Self-approval forbidden
        with pytest.raises(ValueError, match="Self-approval"):
            decide_approval(
                session,
                principal=_principal("author-1", {ReviewerRole.POLICY_APPROVER}),
                submission_id=sub.submission_id,
                approve=True,
                comments="self-approve",
            )

        decide_approval(session, principal=approver, submission_id=sub.submission_id, approve=True, comments="Approved")
        assert sub.state == WorkflowState.APPROVED.value

        # 5. Altered source digest blocks attestation
        altered_sources = [sources[0].model_copy(update={"title": "Tampered Source"})]
        with pytest.raises(ValueError, match="Digest mismatch"):
            attest_submission(
                session,
                principal=approver,
                submission_id=sub.submission_id,
                scheme=scheme,
                rules=rules,
                sources=altered_sources,
                evaluated_at=NOW,
                max_source_age=MAX_AGE,
                environment="test",
            )

        # 6. Valid attestation succeeds and records audit trail
        att1 = attest_submission(
            session,
            principal=approver,
            submission_id=sub.submission_id,
            scheme=scheme,
            rules=rules,
            sources=sources,
            evaluated_at=NOW,
            max_source_age=MAX_AGE,
            environment="test",
        )
        assert att1.is_active is True
        assert sub.state == WorkflowState.ATTESTED.value

        # 7. Incomplete PMAY scheme cannot be submitted
        pmay_scheme = SchemeRecord.model_validate(
            json.loads((REPO_ROOT / "knowledge-base/schemes/SCH-IN-PMAYU2-0001.json").read_text())
        )
        with pytest.raises(ValueError, match="no criteria"):
            submit_policy_inventory(
                session,
                principal=author,
                scheme=pmay_scheme,
                scope=PolicyScope.SCHEME_WIDE,
                rules=[],
                sources=[],
                evaluated_at=NOW,
                max_source_age=MAX_AGE,
            )

        # 8. Audit events recorded
        events = PolicyReviewRepository(session).list_audit_events()
        actions = [e.action for e in events]
        assert "submit_policy_inventory" in actions
        assert "assign_reviewer" in actions
        assert "review_recommend_approval" in actions
        assert "approve_policy_inventory" in actions
        assert "attest_policy_inventory" in actions
        session.commit()
