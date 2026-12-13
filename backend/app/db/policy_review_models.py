"""SQLAlchemy models for policy review submissions, approvals, attestations, and audit events."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class PolicyReviewSubmissionORM(Base):
    __tablename__ = "policy_review_submissions"
    __table_args__ = (
        CheckConstraint("policy_version >= 1", name="ck_prs_version"),
        CheckConstraint("unresolved_count >= 0", name="ck_prs_unresolved"),
        Index("ix_prs_scheme_scope", "scheme_id", "scope"),
        Index("ix_prs_state", "state"),
    )

    submission_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    scheme_id: Mapped[str] = mapped_column(String(64), nullable=False)
    policy_version: Mapped[int] = mapped_column(Integer, nullable=False)
    scope: Mapped[str] = mapped_column(String(32), nullable=False)
    state: Mapped[str] = mapped_column(String(32), nullable=False)
    author_subject_id: Mapped[str] = mapped_column(String(200), nullable=False)
    author_issuer: Mapped[str] = mapped_column(String(300), nullable=False)
    assigned_reviewer_subject_id: Mapped[str | None] = mapped_column(String(200))
    policy_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    source_digests: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False)
    rule_digests: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False)
    inventory_payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    unresolved_count: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class PolicyReviewDecisionORM(Base):
    __tablename__ = "policy_review_decisions"
    __table_args__ = (Index("ix_prd_submission", "submission_id"),)

    decision_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    submission_id: Mapped[str] = mapped_column(
        String(128),
        ForeignKey("policy_review_submissions.submission_id", ondelete="CASCADE"),
        nullable=False,
    )
    reviewer_subject_id: Mapped[str] = mapped_column(String(200), nullable=False)
    reviewer_issuer: Mapped[str] = mapped_column(String(300), nullable=False)
    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    policy_version: Mapped[int] = mapped_column(Integer, nullable=False)
    review_scope: Mapped[str] = mapped_column(String(32), nullable=False)
    evidence_references: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    comments: Mapped[str] = mapped_column(Text, nullable=False)
    request_id: Mapped[str | None] = mapped_column(String(128))
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class PolicyApprovalORM(Base):
    __tablename__ = "policy_approvals"
    __table_args__ = (Index("ix_pa_submission", "submission_id"),)

    approval_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    submission_id: Mapped[str] = mapped_column(
        String(128),
        ForeignKey("policy_review_submissions.submission_id", ondelete="CASCADE"),
        nullable=False,
    )
    approver_subject_id: Mapped[str] = mapped_column(String(200), nullable=False)
    approver_issuer: Mapped[str] = mapped_column(String(300), nullable=False)
    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    comments: Mapped[str] = mapped_column(Text, nullable=False)
    request_id: Mapped[str | None] = mapped_column(String(128))
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class PolicyAttestationORM(Base):
    __tablename__ = "policy_attestations"
    __table_args__ = (
        Index("ix_pat_scheme_scope", "scheme_id", "scope"),
        Index("ix_pat_active", "is_active"),
    )

    attestation_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    submission_id: Mapped[str] = mapped_column(
        String(128),
        ForeignKey("policy_review_submissions.submission_id", ondelete="RESTRICT"),
        nullable=False,
    )
    scheme_id: Mapped[str] = mapped_column(String(64), nullable=False)
    policy_version: Mapped[int] = mapped_column(Integer, nullable=False)
    scope: Mapped[str] = mapped_column(String(32), nullable=False)
    policy_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    source_digests: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False)
    rule_digests: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False)
    criteria_snapshot: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False)
    reviewer_subject_id: Mapped[str] = mapped_column(String(200), nullable=False)
    approver_subject_id: Mapped[str] = mapped_column(String(200), nullable=False)
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    attested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    invalidated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    invalidation_reason: Mapped[str | None] = mapped_column(String(500))


class PolicyAuditEventORM(Base):
    __tablename__ = "policy_audit_events"
    __table_args__ = (
        Index("ix_pae_entity", "entity_type", "entity_id"),
        Index("ix_pae_occurred_at", "occurred_at"),
    )

    event_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    actor_subject_id: Mapped[str] = mapped_column(String(200), nullable=False)
    actor_issuer: Mapped[str] = mapped_column(String(300), nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(128), nullable=False)
    previous_state: Mapped[str | None] = mapped_column(String(64))
    new_state: Mapped[str | None] = mapped_column(String(64))
    reason: Mapped[str | None] = mapped_column(Text)
    digest: Mapped[str | None] = mapped_column(String(64))
    request_id: Mapped[str | None] = mapped_column(String(128))
    outcome: Mapped[str] = mapped_column(String(32), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
