"""Add policy review workflow, attestation, and append-only audit tables.

Revision ID: 0004_policy_review_workflow
Revises: 0003_pmay_geography_persistence
Create Date: 2026-12-13
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0004_policy_review_workflow"
down_revision: Union[str, None] = "0003_pmay_geography_persistence"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "policy_review_submissions",
        sa.Column("submission_id", sa.String(length=128), primary_key=True),
        sa.Column("scheme_id", sa.String(length=64), nullable=False),
        sa.Column("policy_version", sa.Integer(), nullable=False),
        sa.Column("scope", sa.String(length=32), nullable=False),
        sa.Column("state", sa.String(length=32), nullable=False),
        sa.Column("author_subject_id", sa.String(length=200), nullable=False),
        sa.Column("author_issuer", sa.String(length=300), nullable=False),
        sa.Column("assigned_reviewer_subject_id", sa.String(length=200), nullable=True),
        sa.Column("policy_digest", sa.String(length=64), nullable=False),
        sa.Column("source_digests", sa.JSON(), nullable=False),
        sa.Column("rule_digests", sa.JSON(), nullable=False),
        sa.Column("inventory_payload", sa.JSON(), nullable=False),
        sa.Column("unresolved_count", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("policy_version >= 1", name="ck_prs_version"),
        sa.CheckConstraint("unresolved_count >= 0", name="ck_prs_unresolved"),
    )
    op.create_index("ix_prs_scheme_scope", "policy_review_submissions", ["scheme_id", "scope"])
    op.create_index("ix_prs_state", "policy_review_submissions", ["state"])

    op.create_table(
        "policy_review_decisions",
        sa.Column("decision_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "submission_id",
            sa.String(length=128),
            sa.ForeignKey("policy_review_submissions.submission_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("reviewer_subject_id", sa.String(length=200), nullable=False),
        sa.Column("reviewer_issuer", sa.String(length=300), nullable=False),
        sa.Column("decision", sa.String(length=32), nullable=False),
        sa.Column("policy_version", sa.Integer(), nullable=False),
        sa.Column("review_scope", sa.String(length=32), nullable=False),
        sa.Column("evidence_references", sa.JSON(), nullable=False),
        sa.Column("comments", sa.Text(), nullable=False),
        sa.Column("request_id", sa.String(length=128), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_prd_submission", "policy_review_decisions", ["submission_id"])

    op.create_table(
        "policy_approvals",
        sa.Column("approval_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "submission_id",
            sa.String(length=128),
            sa.ForeignKey("policy_review_submissions.submission_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("approver_subject_id", sa.String(length=200), nullable=False),
        sa.Column("approver_issuer", sa.String(length=300), nullable=False),
        sa.Column("decision", sa.String(length=32), nullable=False),
        sa.Column("comments", sa.Text(), nullable=False),
        sa.Column("request_id", sa.String(length=128), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_pa_submission", "policy_approvals", ["submission_id"])

    op.create_table(
        "policy_attestations",
        sa.Column("attestation_id", sa.String(length=128), primary_key=True),
        sa.Column(
            "submission_id",
            sa.String(length=128),
            sa.ForeignKey("policy_review_submissions.submission_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("scheme_id", sa.String(length=64), nullable=False),
        sa.Column("policy_version", sa.Integer(), nullable=False),
        sa.Column("scope", sa.String(length=32), nullable=False),
        sa.Column("policy_digest", sa.String(length=64), nullable=False),
        sa.Column("source_digests", sa.JSON(), nullable=False),
        sa.Column("rule_digests", sa.JSON(), nullable=False),
        sa.Column("criteria_snapshot", sa.JSON(), nullable=False),
        sa.Column("reviewer_subject_id", sa.String(length=200), nullable=False),
        sa.Column("approver_subject_id", sa.String(length=200), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("invalidated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("invalidation_reason", sa.String(length=500), nullable=True),
    )
    op.create_index("ix_pat_scheme_scope", "policy_attestations", ["scheme_id", "scope"])
    op.create_index("ix_pat_active", "policy_attestations", ["is_active"])

    op.create_table(
        "policy_audit_events",
        sa.Column("event_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("actor_subject_id", sa.String(length=200), nullable=False),
        sa.Column("actor_issuer", sa.String(length=300), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("entity_type", sa.String(length=64), nullable=False),
        sa.Column("entity_id", sa.String(length=128), nullable=False),
        sa.Column("previous_state", sa.String(length=64), nullable=True),
        sa.Column("new_state", sa.String(length=64), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("digest", sa.String(length=64), nullable=True),
        sa.Column("request_id", sa.String(length=128), nullable=True),
        sa.Column("outcome", sa.String(length=32), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_pae_entity", "policy_audit_events", ["entity_type", "entity_id"])
    op.create_index("ix_pae_occurred_at", "policy_audit_events", ["occurred_at"])


def downgrade() -> None:
    op.drop_index("ix_pae_occurred_at", table_name="policy_audit_events")
    op.drop_index("ix_pae_entity", table_name="policy_audit_events")
    op.drop_table("policy_audit_events")

    op.drop_index("ix_pat_active", table_name="policy_attestations")
    op.drop_index("ix_pat_scheme_scope", table_name="policy_attestations")
    op.drop_table("policy_attestations")

    op.drop_index("ix_pa_submission", table_name="policy_approvals")
    op.drop_table("policy_approvals")

    op.drop_index("ix_prd_submission", table_name="policy_review_decisions")
    op.drop_table("policy_review_decisions")

    op.drop_index("ix_prs_state", table_name="policy_review_submissions")
    op.drop_index("ix_prs_scheme_scope", table_name="policy_review_submissions")
    op.drop_table("policy_review_submissions")
