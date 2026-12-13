"""Controlled policy review, approval, attestation, and append-only audit workflow."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from enum import StrEnum
from hashlib import sha256
import json
from typing import Any, Sequence
from uuid import uuid4

from sqlalchemy.orm import Session

from app.core.reviewer_auth import ReviewerPrincipal, ReviewerRole, authorize_reviewer
from app.db.policy_review_models import (
    PolicyApprovalORM,
    PolicyAttestationORM,
    PolicyAuditEventORM,
    PolicyReviewDecisionORM,
    PolicyReviewSubmissionORM,
)
from app.db.policy_review_repository import PolicyReviewRepository
from app.schemas.knowledge_base import (
    CriterionDisposition,
    EligibilityRuleRecord,
    PolicyClassification,
    PolicyScope,
    PolicyVertical,
    RuleVerificationStatus,
    SchemeRecord,
    SourceRecord,
    SourceVerificationStatus,
)
from app.schemas.knowledge_base.policy_inventory import criteria_digest


class WorkflowState(StrEnum):
    DRAFT = "draft"
    SUBMITTED_FOR_REVIEW = "submitted_for_review"
    UNDER_REVIEW = "under_review"
    RETURNED_FOR_CHANGES = "returned_for_changes"
    REJECTED = "rejected"
    APPROVED = "approved"
    ATTESTED = "attested"


def _canonical_json_digest(payload: Any) -> str:
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256(raw.encode("utf-8")).hexdigest()


def compute_source_digests(sources: Sequence[SourceRecord]) -> dict[str, str]:
    return {
        s.source_id: _canonical_json_digest(s.model_dump(mode="json"))
        for s in sorted(sources, key=lambda item: item.source_id)
    }


def compute_rule_digests(rules: Sequence[EligibilityRuleRecord]) -> dict[str, str]:
    return {
        r.rule_id: _canonical_json_digest(r.model_dump(mode="json"))
        for r in sorted(rules, key=lambda item: item.rule_id)
    }


def compute_policy_bundle_digest(
    *,
    scheme_id: str,
    scope: str,
    policy_version: int,
    criteria_dig: str,
    source_digests: dict[str, str],
    rule_digests: dict[str, str],
    scheme_validity: dict[str, Any] | None = None,
) -> str:
    return _canonical_json_digest({
        "scheme_id": scheme_id,
        "scope": scope,
        "policy_version": policy_version,
        "criteria_digest": criteria_dig,
        "source_digests": source_digests,
        "rule_digests": rule_digests,
        "scheme_validity": scheme_validity or {},
    })


def _append_audit(
    repo: PolicyReviewRepository,
    *,
    principal: ReviewerPrincipal,
    action: str,
    entity_type: str,
    entity_id: str,
    previous_state: str | None,
    new_state: str | None,
    reason: str | None,
    digest: str | None,
    outcome: str,
    now: datetime,
) -> None:
    repo.append_audit_event(
        PolicyAuditEventORM(
            actor_subject_id=principal.subject_id,
            actor_issuer=principal.issuer,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            previous_state=previous_state,
            new_state=new_state,
            reason=reason,
            digest=digest,
            request_id=principal.request_id,
            outcome=outcome,
            occurred_at=now,
        )
    )


def _validate_submission_inputs(
    scheme: SchemeRecord,
    scope: PolicyScope,
    rules: Sequence[EligibilityRuleRecord],
    sources: Sequence[SourceRecord],
    *,
    evaluated_at: datetime,
    max_source_age: timedelta,
) -> tuple[list[dict[str, Any]], str, dict[str, str], dict[str, str]]:
    scope_inv = (
        scheme.policy_inventory.scheme_wide
        if scope is PolicyScope.SCHEME_WIDE
        else scheme.policy_inventory.verticals.get(PolicyVertical(scope.value))
    )
    if scope_inv is None or not scope_inv.criteria:
        raise ValueError(f"Policy inventory for scope {scope.value!r} has no criteria")

    unresolved = [
        c.criterion_id
        for c in scope_inv.criteria
        if c.classification is PolicyClassification.MANDATORY_ELIGIBILITY
        and c.disposition is CriterionDisposition.UNRESOLVED
    ]
    if unresolved:
        raise ValueError(f"Cannot submit unresolved mandatory criteria: {unresolved}")

    expected_rule_ids = {
        rid
        for c in scope_inv.criteria
        if c.classification is PolicyClassification.MANDATORY_ELIGIBILITY
        and c.disposition is CriterionDisposition.IMPLEMENTED
        for rid in c.rule_ids
    }
    if not expected_rule_ids:
        raise ValueError("Policy inventory must map at least one implemented mandatory rule")

    rules_by_id = {r.rule_id: r for r in rules}
    missing_rules = expected_rule_ids - set(rules_by_id)
    if missing_rules:
        raise ValueError(f"Missing mapped eligibility rules: {sorted(missing_rules)}")

    for rid in expected_rule_ids:
        rule = rules_by_id[rid]
        if rule.scheme_id != scheme.scheme_id:
            raise ValueError(f"Rule {rid} belongs to scheme {rule.scheme_id}, not {scheme.scheme_id}")
        if rule.verification_status is not RuleVerificationStatus.REVIEWED:
            raise ValueError(f"Rule {rid} is not reviewed")

    req_source_ids = set(scheme.source_ids)
    for c in scope_inv.criteria:
        if c.classification is PolicyClassification.MANDATORY_ELIGIBILITY:
            if not c.source_ids:
                raise ValueError(f"Mandatory criterion {c.criterion_id} is missing source_ids")
            req_source_ids.update(c.source_ids)
    for rid in expected_rule_ids:
        req_source_ids.update(rules_by_id[rid].source_ids)

    sources_by_id = {s.source_id: s for s in sources}
    missing_sources = req_source_ids - set(sources_by_id)
    if missing_sources:
        raise ValueError(f"Missing required sources: {sorted(missing_sources)}")

    for sid in req_source_ids:
        src = sources_by_id[sid]
        if src.verification_status is not SourceVerificationStatus.VERIFIED:
            raise ValueError(f"Source {sid} is not verified ({src.verification_status.value})")
        if src.last_checked_at is None or evaluated_at - src.last_checked_at > max_source_age:
            raise ValueError(f"Source {sid} is missing last_checked_at or is stale")

    crit_dig = criteria_digest(scope_inv.criteria)
    src_digs = compute_source_digests([sources_by_id[sid] for sid in sorted(req_source_ids)])
    rule_digs = compute_rule_digests([rules_by_id[rid] for rid in sorted(expected_rule_ids)])
    bundle_dig = compute_policy_bundle_digest(
        scheme_id=scheme.scheme_id,
        scope=scope.value,
        policy_version=scope_inv.version,
        criteria_dig=crit_dig,
        source_digests=src_digs,
        rule_digests=rule_digs,
        scheme_validity=scheme.validity.model_dump(mode="json"),
    )
    criteria_snapshot = [c.model_dump(mode="json") for c in sorted(scope_inv.criteria, key=lambda c: c.criterion_id)]
    return criteria_snapshot, bundle_dig, src_digs, rule_digs


def submit_policy_inventory(
    session: Session,
    *,
    principal: ReviewerPrincipal,
    scheme: SchemeRecord,
    scope: PolicyScope,
    rules: Sequence[EligibilityRuleRecord],
    sources: Sequence[SourceRecord],
    evaluated_at: datetime,
    max_source_age: timedelta,
    submission_id: str | None = None,
) -> PolicyReviewSubmissionORM:
    authorize_reviewer(principal, required_roles=(ReviewerRole.POLICY_AUTHOR, ReviewerRole.POLICY_ADMIN), scope=scope.value)
    criteria_snapshot, bundle_dig, src_digs, rule_digs = _validate_submission_inputs(
        scheme, scope, rules, sources, evaluated_at=evaluated_at, max_source_age=max_source_age
    )
    scope_inv = (
        scheme.policy_inventory.scheme_wide
        if scope is PolicyScope.SCHEME_WIDE
        else scheme.policy_inventory.verticals[PolicyVertical(scope.value)]
    )
    now = datetime.now(timezone.utc)
    sub_id = submission_id or f"SUB-{scheme.scheme_id}-{scope.value}-v{scope_inv.version}-{uuid4().hex[:8]}"
    repo = PolicyReviewRepository(session)
    sub = PolicyReviewSubmissionORM(
        submission_id=sub_id,
        scheme_id=scheme.scheme_id,
        policy_version=scope_inv.version,
        scope=scope.value,
        state=WorkflowState.SUBMITTED_FOR_REVIEW.value,
        author_subject_id=principal.subject_id,
        author_issuer=principal.issuer,
        assigned_reviewer_subject_id=None,
        policy_digest=bundle_dig,
        source_digests=src_digs,
        rule_digests=rule_digs,
        inventory_payload={"criteria_snapshot": criteria_snapshot},
        unresolved_count=0,
        created_at=now,
        updated_at=now,
    )
    repo.add_submission(sub)
    _append_audit(
        repo,
        principal=principal,
        action="submit_policy_inventory",
        entity_type="policy_submission",
        entity_id=sub_id,
        previous_state=WorkflowState.DRAFT.value,
        new_state=WorkflowState.SUBMITTED_FOR_REVIEW.value,
        reason="Submitted complete policy inventory for independent review",
        digest=bundle_dig,
        outcome="success",
        now=now,
    )
    return sub


def assign_reviewer(
    session: Session,
    *,
    principal: ReviewerPrincipal,
    submission_id: str,
    reviewer_subject_id: str,
) -> PolicyReviewSubmissionORM:
    repo = PolicyReviewRepository(session)
    sub = repo.get_submission(submission_id)
    if sub is None:
        raise ValueError(f"Submission {submission_id} not found")
    authorize_reviewer(principal, required_roles=(ReviewerRole.POLICY_ADMIN, ReviewerRole.POLICY_REVIEWER), scope=sub.scope)
    if sub.state not in (WorkflowState.SUBMITTED_FOR_REVIEW.value, WorkflowState.UNDER_REVIEW.value):
        raise ValueError(f"Cannot assign reviewer in state {sub.state}")
    if reviewer_subject_id == sub.author_subject_id:
        raise ValueError("Author cannot be assigned as reviewer of their own submission")
    now = datetime.now(timezone.utc)
    prev = sub.state
    sub.assigned_reviewer_subject_id = reviewer_subject_id
    sub.state = WorkflowState.UNDER_REVIEW.value
    sub.updated_at = now
    _append_audit(
        repo,
        principal=principal,
        action="assign_reviewer",
        entity_type="policy_submission",
        entity_id=submission_id,
        previous_state=prev,
        new_state=WorkflowState.UNDER_REVIEW.value,
        reason=f"Assigned reviewer {reviewer_subject_id}",
        digest=sub.policy_digest,
        outcome="success",
        now=now,
    )
    return sub


def record_review_decision(
    session: Session,
    *,
    principal: ReviewerPrincipal,
    submission_id: str,
    decision: str,
    evidence_references: list[str],
    comments: str,
) -> PolicyReviewDecisionORM:
    repo = PolicyReviewRepository(session)
    sub = repo.get_submission(submission_id)
    if sub is None:
        raise ValueError(f"Submission {submission_id} not found")
    authorize_reviewer(principal, required_roles=(ReviewerRole.POLICY_REVIEWER,), scope=sub.scope)
    if sub.state != WorkflowState.UNDER_REVIEW.value:
        raise ValueError(f"Cannot record review decision in state {sub.state}")
    if principal.subject_id == sub.author_subject_id:
        raise ValueError("Author cannot review their own policy submission")
    if decision not in ("recommend_approval", "return_for_changes", "reject"):
        raise ValueError(f"Invalid review decision: {decision}")

    now = datetime.now(timezone.utc)
    prev = sub.state
    if decision == "return_for_changes":
        sub.state = WorkflowState.RETURNED_FOR_CHANGES.value
    elif decision == "reject":
        sub.state = WorkflowState.REJECTED.value
    sub.updated_at = now

    dec = repo.add_decision(
        PolicyReviewDecisionORM(
            submission_id=submission_id,
            reviewer_subject_id=principal.subject_id,
            reviewer_issuer=principal.issuer,
            decision=decision,
            policy_version=sub.policy_version,
            review_scope=sub.scope,
            evidence_references=evidence_references,
            comments=comments,
            request_id=principal.request_id,
            decided_at=now,
        )
    )
    _append_audit(
        repo,
        principal=principal,
        action=f"review_{decision}",
        entity_type="policy_submission",
        entity_id=submission_id,
        previous_state=prev,
        new_state=sub.state,
        reason=comments,
        digest=sub.policy_digest,
        outcome="success",
        now=now,
    )
    return dec


def decide_approval(
    session: Session,
    *,
    principal: ReviewerPrincipal,
    submission_id: str,
    approve: bool,
    comments: str,
) -> PolicyApprovalORM:
    repo = PolicyReviewRepository(session)
    sub = repo.get_submission(submission_id)
    if sub is None:
        raise ValueError(f"Submission {submission_id} not found")
    authorize_reviewer(principal, required_roles=(ReviewerRole.POLICY_APPROVER,), scope=sub.scope)
    if sub.state != WorkflowState.UNDER_REVIEW.value:
        raise ValueError(f"Cannot approve or reject in state {sub.state}")
    if principal.subject_id == sub.author_subject_id:
        raise ValueError("Self-approval by author is forbidden")
    decisions = repo.list_decisions(submission_id)
    positive_reviews = [d for d in decisions if d.decision == "recommend_approval"]
    if approve and not positive_reviews:
        raise ValueError("Approval requires at least one positive reviewer recommendation")
    if any(d.reviewer_subject_id == principal.subject_id for d in positive_reviews):
        raise ValueError("Reviewer cannot also act as approver on the same submission")

    now = datetime.now(timezone.utc)
    prev = sub.state
    new_state = WorkflowState.APPROVED.value if approve else WorkflowState.REJECTED.value
    sub.state = new_state
    sub.updated_at = now

    approval = repo.add_approval(
        PolicyApprovalORM(
            submission_id=submission_id,
            approver_subject_id=principal.subject_id,
            approver_issuer=principal.issuer,
            decision="approved" if approve else "rejected",
            comments=comments,
            request_id=principal.request_id,
            approved_at=now,
        )
    )
    _append_audit(
        repo,
        principal=principal,
        action="approve_policy_inventory" if approve else "reject_policy_inventory",
        entity_type="policy_submission",
        entity_id=submission_id,
        previous_state=prev,
        new_state=new_state,
        reason=comments,
        digest=sub.policy_digest,
        outcome="success",
        now=now,
    )
    return approval


def attest_submission(
    session: Session,
    *,
    principal: ReviewerPrincipal,
    submission_id: str,
    scheme: SchemeRecord,
    rules: Sequence[EligibilityRuleRecord],
    sources: Sequence[SourceRecord],
    evaluated_at: datetime,
    max_source_age: timedelta,
    environment: str = "production",
) -> PolicyAttestationORM:
    repo = PolicyReviewRepository(session)
    sub = repo.get_submission(submission_id)
    if sub is None:
        raise ValueError(f"Submission {submission_id} not found")
    authorize_reviewer(principal, required_roles=(ReviewerRole.POLICY_APPROVER, ReviewerRole.POLICY_ADMIN), scope=sub.scope)
    if principal.is_test_identity and environment != "test":
        raise ValueError("Test identities cannot attest policy outside the test environment")
    if sub.state != WorkflowState.APPROVED.value:
        raise ValueError(f"Submission must be APPROVED before attestation (current: {sub.state})")
    if scheme.scheme_id != sub.scheme_id:
        raise ValueError("Scheme ID mismatch during attestation")

    scope = PolicyScope(sub.scope)
    criteria_snapshot, current_bundle_dig, current_src_digs, current_rule_digs = _validate_submission_inputs(
        scheme, scope, rules, sources, evaluated_at=evaluated_at, max_source_age=max_source_age
    )
    if (
        current_bundle_dig != sub.policy_digest
        or current_src_digs != sub.source_digests
        or current_rule_digs != sub.rule_digests
    ):
        raise ValueError("Digest mismatch: scheme, rules, or sources changed since approval")

    approvals = [a for a in repo.list_approvals(submission_id) if a.decision == "approved"]
    decisions = [d for d in repo.list_decisions(submission_id) if d.decision == "recommend_approval"]
    if not approvals or not decisions:
        raise ValueError("Missing required review decision or approval record")

    now = datetime.now(timezone.utc)
    # Invalidate any prior active attestation for (scheme_id, scope) without deleting history.
    for old_att in repo.list_attestations(sub.scheme_id, sub.scope):
        if old_att.is_active:
            old_att.is_active = False
            old_att.invalidated_at = now
            old_att.invalidation_reason = f"Superseded by attestation for submission {submission_id}"
            _append_audit(
                repo,
                principal=principal,
                action="invalidate_attestation",
                entity_type="policy_attestation",
                entity_id=old_att.attestation_id,
                previous_state="active",
                new_state="invalidated",
                reason=old_att.invalidation_reason,
                digest=old_att.policy_digest,
                outcome="success",
                now=now,
            )

    att_id = f"ATT-{sub.scheme_id}-{sub.scope}-v{sub.policy_version}-{uuid4().hex[:8]}"
    att = repo.add_attestation(
        PolicyAttestationORM(
            attestation_id=att_id,
            submission_id=submission_id,
            scheme_id=sub.scheme_id,
            policy_version=sub.policy_version,
            scope=sub.scope,
            policy_digest=sub.policy_digest,
            source_digests=sub.source_digests,
            rule_digests=sub.rule_digests,
            criteria_snapshot=criteria_snapshot,
            reviewer_subject_id=decisions[-1].reviewer_subject_id,
            approver_subject_id=approvals[-1].approver_subject_id,
            approved_at=approvals[-1].approved_at,
            attested_at=now,
            is_active=True,
        )
    )
    sub.state = WorkflowState.ATTESTED.value
    sub.updated_at = now
    _append_audit(
        repo,
        principal=principal,
        action="attest_policy_inventory",
        entity_type="policy_attestation",
        entity_id=att_id,
        previous_state=WorkflowState.APPROVED.value,
        new_state=WorkflowState.ATTESTED.value,
        reason="Attested approved policy inventory with bound digests",
        digest=sub.policy_digest,
        outcome="success",
        now=now,
    )
    return att


def invalidate_attestation(
    session: Session,
    *,
    principal: ReviewerPrincipal,
    attestation_id: str,
    reason: str,
) -> PolicyAttestationORM:
    authorize_reviewer(principal, required_roles=(ReviewerRole.POLICY_ADMIN, ReviewerRole.POLICY_APPROVER))
    att = session.get(PolicyAttestationORM, attestation_id)
    if att is None:
        raise ValueError(f"Attestation {attestation_id} not found")
    now = datetime.now(timezone.utc)
    att.is_active = False
    att.invalidated_at = now
    att.invalidation_reason = reason
    repo = PolicyReviewRepository(session)
    _append_audit(
        repo,
        principal=principal,
        action="invalidate_attestation",
        entity_type="policy_attestation",
        entity_id=attestation_id,
        previous_state="active",
        new_state="invalidated",
        reason=reason,
        digest=att.policy_digest,
        outcome="success",
        now=now,
    )
    return att
