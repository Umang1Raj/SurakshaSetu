"""Protected FastAPI routes for policy review, attestation, audit history, and geography inspection."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import Field, StrictBool, StrictStr
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.reviewer_auth import (
    ReviewerPrincipal,
    ReviewerRole,
    authorize_reviewer,
    require_reviewer_principal,
)
from app.db.geography_repository import GeographicRepository
from app.db.policy_review_repository import PolicyReviewRepository
from app.db.session import get_db_session
from app.schemas.knowledge_base import (
    EligibilityRuleRecord,
    PolicyScope,
    SchemeRecord,
    SourceRecord,
)
from app.schemas.knowledge_base.common import StrictModel
from app.services.policy_review_service import (
    assign_reviewer,
    attest_submission,
    decide_approval,
    record_review_decision,
    submit_policy_inventory,
)


router = APIRouter(prefix="/admin/policy-review", tags=["policy-review"])


class SubmitPolicyRequest(StrictModel):
    scheme: SchemeRecord
    scope: PolicyScope
    rules: list[EligibilityRuleRecord]
    sources: list[SourceRecord]
    evaluated_at: datetime | None = None
    max_source_age_days: int = Field(default=30, ge=1)


class AssignReviewerRequest(StrictModel):
    reviewer_subject_id: StrictStr


class ReviewDecisionRequest(StrictModel):
    decision: StrictStr
    evidence_references: list[StrictStr] = Field(default_factory=list)
    comments: StrictStr


class ApprovalRequest(StrictModel):
    approve: StrictBool
    comments: StrictStr


class AttestRequest(StrictModel):
    scheme: SchemeRecord
    rules: list[EligibilityRuleRecord]
    sources: list[SourceRecord]
    evaluated_at: datetime | None = None
    max_source_age_days: int = Field(default=30, ge=1)


@router.post("/submissions", status_code=status.HTTP_201_CREATED)
def api_submit_policy(
    payload: SubmitPolicyRequest,
    principal: ReviewerPrincipal = Depends(require_reviewer_principal),
    session: Session = Depends(get_db_session),
) -> dict[str, Any]:
    from datetime import timedelta

    try:
        sub = submit_policy_inventory(
            session,
            principal=principal,
            scheme=payload.scheme,
            scope=payload.scope,
            rules=payload.rules,
            sources=payload.sources,
            evaluated_at=payload.evaluated_at or datetime.now(timezone.utc),
            max_source_age=timedelta(days=payload.max_source_age_days),
        )
        session.commit()
    except ValueError as exc:
        session.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return {
        "submission_id": sub.submission_id,
        "scheme_id": sub.scheme_id,
        "scope": sub.scope,
        "state": sub.state,
        "policy_version": sub.policy_version,
        "policy_digest": sub.policy_digest,
        "author_subject_id": sub.author_subject_id,
        "request_id": principal.request_id,
    }


@router.get("/submissions/{submission_id}")
def api_get_submission(
    submission_id: str,
    principal: ReviewerPrincipal = Depends(require_reviewer_principal),
    session: Session = Depends(get_db_session),
) -> dict[str, Any]:
    sub = PolicyReviewRepository(session).get_submission(submission_id)
    if sub is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Submission not found")
    authorize_reviewer(
        principal,
        required_roles=(
            ReviewerRole.POLICY_AUTHOR,
            ReviewerRole.POLICY_REVIEWER,
            ReviewerRole.POLICY_APPROVER,
            ReviewerRole.POLICY_ADMIN,
            ReviewerRole.READ_ONLY_AUDITOR,
        ),
        scope=sub.scope,
    )
    return {
        "submission_id": sub.submission_id,
        "scheme_id": sub.scheme_id,
        "scope": sub.scope,
        "state": sub.state,
        "policy_version": sub.policy_version,
        "policy_digest": sub.policy_digest,
        "author_subject_id": sub.author_subject_id,
        "assigned_reviewer_subject_id": sub.assigned_reviewer_subject_id,
    }


@router.post("/submissions/{submission_id}/assign")
def api_assign_reviewer(
    submission_id: str,
    payload: AssignReviewerRequest,
    principal: ReviewerPrincipal = Depends(require_reviewer_principal),
    session: Session = Depends(get_db_session),
) -> dict[str, Any]:
    try:
        sub = assign_reviewer(
            session,
            principal=principal,
            submission_id=submission_id,
            reviewer_subject_id=payload.reviewer_subject_id,
        )
        session.commit()
    except ValueError as exc:
        session.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return {"submission_id": sub.submission_id, "state": sub.state, "assigned_reviewer_subject_id": sub.assigned_reviewer_subject_id}


@router.post("/submissions/{submission_id}/decisions")
def api_record_decision(
    submission_id: str,
    payload: ReviewDecisionRequest,
    principal: ReviewerPrincipal = Depends(require_reviewer_principal),
    session: Session = Depends(get_db_session),
) -> dict[str, Any]:
    try:
        dec = record_review_decision(
            session,
            principal=principal,
            submission_id=submission_id,
            decision=payload.decision,
            evidence_references=payload.evidence_references,
            comments=payload.comments,
        )
        session.commit()
    except ValueError as exc:
        session.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return {"decision_id": dec.decision_id, "submission_id": dec.submission_id, "decision": dec.decision}


@router.post("/submissions/{submission_id}/approval")
def api_decide_approval(
    submission_id: str,
    payload: ApprovalRequest,
    principal: ReviewerPrincipal = Depends(require_reviewer_principal),
    session: Session = Depends(get_db_session),
) -> dict[str, Any]:
    try:
        app_row = decide_approval(
            session,
            principal=principal,
            submission_id=submission_id,
            approve=payload.approve,
            comments=payload.comments,
        )
        session.commit()
    except ValueError as exc:
        session.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return {"approval_id": app_row.approval_id, "submission_id": app_row.submission_id, "decision": app_row.decision}


@router.post("/submissions/{submission_id}/attest", status_code=status.HTTP_201_CREATED)
def api_attest_submission(
    submission_id: str,
    payload: AttestRequest,
    request: Request,
    principal: ReviewerPrincipal = Depends(require_reviewer_principal),
    session: Session = Depends(get_db_session),
) -> dict[str, Any]:
    from datetime import timedelta

    settings = getattr(request.app.state, "settings", None) or get_settings()
    try:
        att = attest_submission(
            session,
            principal=principal,
            submission_id=submission_id,
            scheme=payload.scheme,
            rules=payload.rules,
            sources=payload.sources,
            evaluated_at=payload.evaluated_at or datetime.now(timezone.utc),
            max_source_age=timedelta(days=payload.max_source_age_days),
            environment=settings.environment,
        )
        session.commit()
    except ValueError as exc:
        session.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return {
        "attestation_id": att.attestation_id,
        "scheme_id": att.scheme_id,
        "scope": att.scope,
        "policy_version": att.policy_version,
        "policy_digest": att.policy_digest,
        "is_active": att.is_active,
    }


@router.get("/schemes/{scheme_id}/attestations")
def api_list_attestations(
    scheme_id: str,
    scope: str | None = None,
    principal: ReviewerPrincipal = Depends(require_reviewer_principal),
    session: Session = Depends(get_db_session),
) -> list[dict[str, Any]]:
    authorize_reviewer(
        principal,
        required_roles=(
            ReviewerRole.POLICY_AUTHOR,
            ReviewerRole.POLICY_REVIEWER,
            ReviewerRole.POLICY_APPROVER,
            ReviewerRole.POLICY_ADMIN,
            ReviewerRole.READ_ONLY_AUDITOR,
        ),
        scope=scope,
    )
    rows = PolicyReviewRepository(session).list_attestations(scheme_id, scope=scope)
    return [
        {
            "attestation_id": r.attestation_id,
            "scheme_id": r.scheme_id,
            "scope": r.scope,
            "policy_version": r.policy_version,
            "policy_digest": r.policy_digest,
            "is_active": r.is_active,
            "invalidation_reason": r.invalidation_reason,
        }
        for r in rows
    ]


@router.get("/audit-events")
def api_list_audit_events(
    entity_type: str | None = None,
    entity_id: str | None = None,
    principal: ReviewerPrincipal = Depends(require_reviewer_principal),
    session: Session = Depends(get_db_session),
) -> list[dict[str, Any]]:
    authorize_reviewer(
        principal,
        required_roles=(ReviewerRole.READ_ONLY_AUDITOR, ReviewerRole.POLICY_ADMIN, ReviewerRole.POLICY_APPROVER),
    )
    rows = PolicyReviewRepository(session).list_audit_events(entity_type=entity_type, entity_id=entity_id)
    return [
        {
            "event_id": e.event_id,
            "actor_subject_id": e.actor_subject_id,
            "action": e.action,
            "entity_type": e.entity_type,
            "entity_id": e.entity_id,
            "previous_state": e.previous_state,
            "new_state": e.new_state,
            "digest": e.digest,
            "request_id": e.request_id,
            "outcome": e.outcome,
            "occurred_at": e.occurred_at.isoformat(),
        }
        for e in rows
    ]


@router.get("/geography-versions")
def api_list_geography_versions(
    principal: ReviewerPrincipal = Depends(require_reviewer_principal),
    session: Session = Depends(get_db_session),
) -> list[dict[str, Any]]:
    authorize_reviewer(
        principal,
        required_roles=(
            ReviewerRole.POLICY_AUTHOR,
            ReviewerRole.POLICY_REVIEWER,
            ReviewerRole.POLICY_APPROVER,
            ReviewerRole.POLICY_ADMIN,
            ReviewerRole.READ_ONLY_AUDITOR,
        ),
    )
    versions = GeographicRepository(session).list_latest_versions()
    return [
        {
            "dataset_version_id": v.dataset_version_id,
            "source_id": v.source_id,
            "data_version": v.data_version,
            "source_sha256": v.source_sha256,
            "source_verification_status": v.source_verification_status,
            "imported_record_count": v.imported_record_count,
        }
        for v in versions
    ]
