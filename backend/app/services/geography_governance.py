"""Authenticated geographic dataset coverage approval service."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.reviewer_auth import ReviewerPrincipal, ReviewerRole, authorize_reviewer
from app.db.geography_models import DatasetVersionORM
from app.db.policy_review_models import PolicyAuditEventORM
from app.db.policy_review_repository import PolicyReviewRepository


def decide_geographic_coverage(
    session: Session,
    *,
    principal: ReviewerPrincipal,
    dataset_version_id: str,
    approve: bool,
    coverage_complete: bool,
    includes_subsequent_notifications: bool,
    evidence_references: list[str],
    rationale: str,
) -> DatasetVersionORM:
    """Approve or reject geographic dataset coverage completeness with audit logging."""
    authorize_reviewer(
        principal,
        required_roles=(ReviewerRole.POLICY_APPROVER, ReviewerRole.POLICY_ADMIN),
    )
    dv = session.get(DatasetVersionORM, dataset_version_id)
    if dv is None:
        raise ValueError(f"Dataset version {dataset_version_id} not found")
    if not rationale.strip():
        raise ValueError("Rationale is required for geographic coverage decisions")
    if approve and not evidence_references:
        raise ValueError("Evidence references are required to approve geographic coverage")

    prev_state = f"{dv.source_verification_status}|cc={dv.coverage_complete}|sub={dv.includes_subsequent_notifications}"
    if approve:
        dv.source_verification_status = "verified"
        dv.coverage_complete = bool(coverage_complete)
        dv.includes_subsequent_notifications = bool(includes_subsequent_notifications)
    else:
        dv.source_verification_status = "unverified"
        dv.coverage_complete = False
        dv.includes_subsequent_notifications = False

    new_state = f"{dv.source_verification_status}|cc={dv.coverage_complete}|sub={dv.includes_subsequent_notifications}"
    now = datetime.now(timezone.utc)
    PolicyReviewRepository(session).append_audit_event(
        PolicyAuditEventORM(
            actor_subject_id=principal.subject_id,
            actor_issuer=principal.issuer,
            action="approve_geographic_coverage" if approve else "reject_geographic_coverage",
            entity_type="geographic_dataset_version",
            entity_id=dataset_version_id,
            previous_state=prev_state,
            new_state=new_state,
            reason=f"{rationale} (evidence: {', '.join(evidence_references)})",
            digest=dv.source_sha256,
            request_id=principal.request_id,
            outcome="success",
            occurred_at=now,
        )
    )
    session.flush()
    return dv
