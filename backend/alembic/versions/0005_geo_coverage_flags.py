"""Add coverage_complete and includes_subsequent_notifications to pmay_dataset_versions.

Revision ID: 0005_geo_coverage_flags
Revises: 0004_policy_review_workflow
Create Date: 2026-12-13
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0005_geo_coverage_flags"
down_revision: Union[str, None] = "0004_policy_review_workflow"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "pmay_dataset_versions",
        sa.Column("coverage_complete", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "pmay_dataset_versions",
        sa.Column("includes_subsequent_notifications", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("pmay_dataset_versions", "includes_subsequent_notifications")
    op.drop_column("pmay_dataset_versions", "coverage_complete")
