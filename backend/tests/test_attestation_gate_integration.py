"""Integration tests for DatabaseAttestationVerifier and eligibility gate enforcement."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import json
import pathlib

from alembic import command
from alembic.config import Config
from sqlalchemy.orm import Session, sessionmaker

from app.core.reviewer_auth import ReviewerPrincipal, ReviewerRole
from app.db.session import create_engine_for_url
from app.schemas.applicant_facts import ApplicantFact, ApplicantFacts
from app.schemas.knowledge_base import (
    CriterionDisposition,
    EligibilityRuleRecord,
    InventoryAttestation,
    InventoryStatus,
    PolicyClassification,
    PolicyCriterion,
    PolicyScope,
    PolicyScopeInventory,
    RuleVerificationStatus,
    SchemeRecord,
    SchemeVerificationStatus,
    SourceRecord,
    SourceVerificationStatus,
)
from app.schemas.knowledge_base.policy_inventory import criteria_digest
from app.services.attestation_verifier import DatabaseAttestationVerifier, StaticTestAttestationVerifier
from app.services.eligibility_evaluator import EvaluationOutcome
from app.services.eligibility_gate import (
    EligibilityGateIssueCode,
    EligibilityGatePolicy,
    MissingEffectiveDatePolicy,
    evaluate_eligibility_with_gates,
)
from app.services.policy_review_service import (
    assign_reviewer,
    attest_submission,
    decide_approval,
    invalidate_attestation,
    record_review_decision,
    submit_policy_inventory,
)


BACKEND_DIR = pathlib.Path(__file__).resolve().parents[1]
REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
NOW = datetime(2026, 6, 1, 10, 0, tzinfo=timezone.utc)
EVAL_DATE = date(2026, 6, 1)
POLICY = EligibilityGatePolicy(
    max_source_age=timedelta(days=30),
    missing_effective_date_policy=MissingEffectiveDatePolicy.UNBOUNDED,
    authorized_policy_reviewers=frozenset({"reviewer-1", "approver-1"}),
    require_server_attestation=True,
)


def _setup_session_factory(tmp_path: pathlib.Path) -> sessionmaker[Session]:
    db_url = f"sqlite:///{tmp_path / 'att_gate.db'}"
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.attributes["database_url"] = db_url
    command.upgrade(cfg, "head")
    engine = create_engine_for_url(db_url)
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def _principal(sub: str, role: ReviewerRole) -> ReviewerPrincipal:
    return ReviewerPrincipal(
        subject_id=sub,
        issuer="https://idp.test.local",
        roles=frozenset({role}),
        allowed_scopes=frozenset({"scheme_wide"}),
        authenticated_at=NOW,
        request_id="req-att-1",
        is_test_identity=True,
    )


def _synthetic_bundle():
    scheme_raw = json.loads((REPO_ROOT / "knowledge-base/examples/synthetic/schemes/SCH-KA-0001.json").read_text())
    rule_raw = json.loads((REPO_ROOT / "knowledge-base/examples/synthetic/eligibility-rules/RULE-KA-0001.json").read_text())
    src_raw = json.loads((REPO_ROOT / "knowledge-base/examples/synthetic/sources/SRC-KA-0001.json").read_text())

    rule = EligibilityRuleRecord.model_validate(rule_raw).model_copy(
        update={
            "verification_status": RuleVerificationStatus.REVIEWED,
            "reviewed_at": NOW,
            "reviewed_by": "reviewer-1",
            "fact_max_age_days": 30,
        }
    )
    blc_rule = rule.model_copy(
        update={
            "rule_id": "RULE-KA-0002",
            "group_id": "BLC_GROUP",
            "criterion_id": "blc_criterion",
            "policy_scope": PolicyScope.BLC,
        }
    )
    src = SourceRecord.model_validate(src_raw).model_copy(
        update={
            "verification_status": SourceVerificationStatus.VERIFIED,
            "reviewed_at": NOW,
            "reviewed_by": "reviewer-1",
            "last_checked_at": NOW,
        }
    )
    crit = PolicyCriterion(
        criterion_id=rule.criterion_id,
        classification=PolicyClassification.MANDATORY_ELIGIBILITY,
        disposition=CriterionDisposition.IMPLEMENTED,
        source_ids=[src.source_id],
        rule_ids=[rule.rule_id],
        reviewed_at=NOW,
        reviewed_by="reviewer-1",
    )
    blc_crit = PolicyCriterion(
        criterion_id=blc_rule.criterion_id,
        classification=PolicyClassification.MANDATORY_ELIGIBILITY,
        disposition=CriterionDisposition.IMPLEMENTED,
        source_ids=[src.source_id],
        rule_ids=[blc_rule.rule_id],
        reviewed_at=NOW,
        reviewed_by="reviewer-1",
    )
    scope_inv = PolicyScopeInventory(
        status=InventoryStatus.COMPLETE,
        version=1,
        criteria=[crit],
        attestation_history=[
            InventoryAttestation(
                version=1,
                scope=PolicyScope.SCHEME_WIDE,
                criteria_snapshot=[crit],
                criteria_digest=criteria_digest([crit]),
                attested_at=NOW,
                attested_by="approver-1",
            )
        ],
    )
    blc_inv = PolicyScopeInventory(
        status=InventoryStatus.COMPLETE,
        version=1,
        criteria=[blc_crit],
        attestation_history=[
            InventoryAttestation(
                version=1,
                scope=PolicyScope.BLC,
                criteria_snapshot=[blc_crit],
                criteria_digest=criteria_digest([blc_crit]),
                attested_at=NOW,
                attested_by="approver-1",
            )
        ],
    )
    scheme = SchemeRecord.model_validate(scheme_raw).model_copy(
        update={
            "eligibility_rule_ids": [rule.rule_id, blc_rule.rule_id],
            "source_ids": [src.source_id],
            "verification_status": SchemeVerificationStatus.REVIEWED,
            "last_verified_at": NOW,
            "reviewed_by": "reviewer-1",
        }
    )
    verticals = dict(scheme.policy_inventory.verticals)
    from app.schemas.knowledge_base import PolicyVertical
    verticals[PolicyVertical.BLC] = blc_inv
    scheme = scheme.model_copy(
        update={"policy_inventory": scheme.policy_inventory.model_copy(update={"scheme_wide": scope_inv, "verticals": verticals})}
    )
    facts = ApplicantFacts(
        facts={
            "age_years": ApplicantFact(
                fact_id="age_years",
                value=25,
                provenance="officially_verified",
                verification_status="verified",
                evidence_reference="evidence:test:age",
                verified_at=NOW,
                verified_by="test-verifier",
            )
        }
    )
    return scheme, [rule, blc_rule], [src], facts


def test_gate_enforces_server_attestation_and_blocks_tampering_or_invalidation(tmp_path: pathlib.Path) -> None:
    session_factory = _setup_session_factory(tmp_path)
    scheme, rules, sources, facts = _synthetic_bundle()
    author = _principal("author-1", ReviewerRole.POLICY_AUTHOR)
    reviewer = _principal("reviewer-1", ReviewerRole.POLICY_REVIEWER)
    approver = _principal("approver-1", ReviewerRole.POLICY_APPROVER)

    with session_factory() as session:
        verifier = DatabaseAttestationVerifier(session)

        # 1. No DB attestation -> fails closed
        res_missing = evaluate_eligibility_with_gates(
            scheme, rules, sources, facts, EVAL_DATE, NOW, POLICY, vertical="blc", attestation_verifier=verifier
        )
        assert res_missing.outcome is EvaluationOutcome.UNKNOWN
        assert res_missing.authoritative is False
        assert any(i.reason_code is EligibilityGateIssueCode.POLICY_INVENTORY_ATTESTATION_INVALID for i in res_missing.issues)

        # 2. Complete workflow & attest both SCHEME_WIDE and BLC
        for sc in (PolicyScope.SCHEME_WIDE, PolicyScope.BLC):
            sc_reviewer = ReviewerPrincipal(
                subject_id="reviewer-1",
                issuer="https://idp.test.local",
                roles=frozenset({ReviewerRole.POLICY_REVIEWER}),
                allowed_scopes=frozenset({"*"}),
                authenticated_at=NOW,
                request_id="req-att-1",
                is_test_identity=True,
            )
            sc_author = ReviewerPrincipal(
                subject_id="author-1",
                issuer="https://idp.test.local",
                roles=frozenset({ReviewerRole.POLICY_AUTHOR}),
                allowed_scopes=frozenset({"*"}),
                authenticated_at=NOW,
                request_id="req-att-1",
                is_test_identity=True,
            )
            sc_approver = ReviewerPrincipal(
                subject_id="approver-1",
                issuer="https://idp.test.local",
                roles=frozenset({ReviewerRole.POLICY_APPROVER}),
                allowed_scopes=frozenset({"*"}),
                authenticated_at=NOW,
                request_id="req-att-1",
                is_test_identity=True,
            )
            sub = submit_policy_inventory(
                session, principal=sc_author, scheme=scheme, scope=sc,
                rules=rules, sources=sources, evaluated_at=NOW, max_source_age=timedelta(days=30),
            )
            assign_reviewer(session, principal=sc_reviewer, submission_id=sub.submission_id, reviewer_subject_id="reviewer-1")
            record_review_decision(
                session, principal=sc_reviewer, submission_id=sub.submission_id,
                decision="recommend_approval", evidence_references=["SRC-KA-0001"], comments="Verified",
            )
            decide_approval(session, principal=sc_approver, submission_id=sub.submission_id, approve=True, comments="Approved")
            last_att = attest_submission(
                session, principal=sc_approver, submission_id=sub.submission_id, scheme=scheme,
                rules=rules, sources=sources, evaluated_at=NOW, max_source_age=timedelta(days=30), environment="test",
            )
        att = last_att
        session.commit()

        # 3. Valid attestation -> authoritative PASS
        res_ok = evaluate_eligibility_with_gates(
            scheme, rules, sources, facts, EVAL_DATE, NOW, POLICY, vertical="blc", attestation_verifier=verifier
        )
        assert res_ok.outcome is EvaluationOutcome.PASS
        assert res_ok.gates_passed is True
        assert res_ok.authoritative is True

        # 4. Tampered rule contents -> digest mismatch -> UNKNOWN
        tampered_rules = [rules[0].model_copy(update={"description": "Tampered rule description"}), rules[1]]
        res_tampered = evaluate_eligibility_with_gates(
            scheme, tampered_rules, sources, facts, EVAL_DATE, NOW, POLICY, vertical="blc", attestation_verifier=verifier
        )
        assert res_tampered.outcome is EvaluationOutcome.UNKNOWN
        assert res_tampered.authoritative is False

        # 4b. Tampered scheme validity -> digest mismatch -> UNKNOWN
        tampered_scheme = scheme.model_copy(
            update={"validity": scheme.validity.model_copy(update={"effective_until": date(2027, 12, 31)})}
        )
        res_validity = evaluate_eligibility_with_gates(
            tampered_scheme, rules, sources, facts, EVAL_DATE, NOW, POLICY, vertical="blc", attestation_verifier=verifier
        )
        assert res_validity.outcome is EvaluationOutcome.UNKNOWN
        assert res_validity.authoritative is False

        # 5. Invalidated attestation cannot be replayed
        invalidate_attestation(session, principal=approver, attestation_id=att.attestation_id, reason="Source superseded")
        session.commit()
        res_invalidated = evaluate_eligibility_with_gates(
            scheme, rules, sources, facts, EVAL_DATE, NOW, POLICY, vertical="blc", attestation_verifier=verifier
        )
        assert res_invalidated.outcome is EvaluationOutcome.UNKNOWN
        assert res_invalidated.authoritative is False

        # 6. Test verifier cannot be used in production mode
        prod_verifier = StaticTestAttestationVerifier(environment="production")
        assert prod_verifier.verify(scheme, PolicyScope.SCHEME_WIDE, rules, sources).valid is False


def test_pmay_scheme_cannot_produce_authoritative_result_with_db_verifier(tmp_path: pathlib.Path) -> None:
    session_factory = _setup_session_factory(tmp_path)
    pmay_scheme = SchemeRecord.model_validate(
        json.loads((REPO_ROOT / "knowledge-base/schemes/SCH-IN-PMAYU2-0001.json").read_text())
    )
    pmay_rules = [
        EligibilityRuleRecord.model_validate(json.loads(p.read_text()))
        for p in sorted((REPO_ROOT / "knowledge-base/eligibility-rules").glob("RULE-IN-PMAYU2-COMMON-*.json"))
    ]
    pmay_sources = [
        SourceRecord.model_validate(json.loads(p.read_text()))
        for p in sorted((REPO_ROOT / "knowledge-base/sources").glob("SRC-IN-PMAYU20-*.json"))
    ]
    with session_factory() as session:
        res = evaluate_eligibility_with_gates(
            pmay_scheme, pmay_rules, pmay_sources, ApplicantFacts(facts={}), EVAL_DATE, NOW, POLICY,
            vertical="blc", attestation_verifier=DatabaseAttestationVerifier(session),
        )
        assert res.outcome is EvaluationOutcome.UNKNOWN
        assert res.gates_passed is False
        assert res.authoritative is False
