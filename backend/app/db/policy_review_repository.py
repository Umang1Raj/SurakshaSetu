"""Repository for policy review submissions, approvals, attestations, and append-only audit events."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from .policy_review_models import (
    PolicyApprovalORM,
    PolicyAttestationORM,
    PolicyAuditEventORM,
    PolicyReviewDecisionORM,
    PolicyReviewSubmissionORM,
)


class PolicyReviewRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_submission(self, submission_id: str) -> PolicyReviewSubmissionORM | None:
        return self.session.get(PolicyReviewSubmissionORM, submission_id)

    def add_submission(self, submission: PolicyReviewSubmissionORM) -> PolicyReviewSubmissionORM:
        self.session.add(submission)
        self.session.flush()
        return submission

    def add_decision(self, decision: PolicyReviewDecisionORM) -> PolicyReviewDecisionORM:
        self.session.add(decision)
        self.session.flush()
        return decision

    def list_decisions(self, submission_id: str) -> list[PolicyReviewDecisionORM]:
        stmt = (
            select(PolicyReviewDecisionORM)
            .where(PolicyReviewDecisionORM.submission_id == submission_id)
            .order_by(PolicyReviewDecisionORM.decision_id.asc())
        )
        return list(self.session.scalars(stmt).all())

    def add_approval(self, approval: PolicyApprovalORM) -> PolicyApprovalORM:
        self.session.add(approval)
        self.session.flush()
        return approval

    def list_approvals(self, submission_id: str) -> list[PolicyApprovalORM]:
        stmt = (
            select(PolicyApprovalORM)
            .where(PolicyApprovalORM.submission_id == submission_id)
            .order_by(PolicyApprovalORM.approval_id.asc())
        )
        return list(self.session.scalars(stmt).all())

    def add_attestation(self, attestation: PolicyAttestationORM) -> PolicyAttestationORM:
        self.session.add(attestation)
        self.session.flush()
        return attestation

    def list_attestations(self, scheme_id: str, scope: str | None = None) -> list[PolicyAttestationORM]:
        stmt = select(PolicyAttestationORM).where(PolicyAttestationORM.scheme_id == scheme_id)
        if scope is not None:
            stmt = stmt.where(PolicyAttestationORM.scope == scope)
        stmt = stmt.order_by(PolicyAttestationORM.attested_at.asc())
        return list(self.session.scalars(stmt).all())

    def append_audit_event(self, event: PolicyAuditEventORM) -> PolicyAuditEventORM:
        self.session.add(event)
        self.session.flush()
        return event

    def list_audit_events(
        self,
        *,
        entity_type: str | None = None,
        entity_id: str | None = None,
    ) -> list[PolicyAuditEventORM]:
        stmt = select(PolicyAuditEventORM)
        if entity_type is not None:
            stmt = stmt.where(PolicyAuditEventORM.entity_type == entity_type)
        if entity_id is not None:
            stmt = stmt.where(PolicyAuditEventORM.entity_id == entity_id)
        stmt = stmt.order_by(PolicyAuditEventORM.event_id.asc())
        return list(self.session.scalars(stmt).all())
