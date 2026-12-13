"""Add pmay_town_notifications table for persistent town notification intake."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0006_town_notifications"
down_revision = "0005_geo_coverage_flags"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "pmay_town_notifications",
        sa.Column("notification_id", sa.String(length=128), nullable=False),
        sa.Column("dedupe_key", sa.String(length=512), nullable=False),
        sa.Column("notification_number", sa.String(length=200), nullable=False),
        sa.Column("issuing_authority", sa.String(length=300), nullable=False),
        sa.Column("state_or_ut", sa.String(length=128), nullable=False),
        sa.Column("publication_date", sa.String(length=32), nullable=False),
        sa.Column("effective_date", sa.String(length=32), nullable=False),
        sa.Column("town_name", sa.String(length=300), nullable=False),
        sa.Column("census_code", sa.String(length=32), nullable=True),
        sa.Column("ulb_code", sa.String(length=32), nullable=True),
        sa.Column("geographic_classification", sa.String(length=64), nullable=False),
        sa.Column("source_url", sa.String(length=1000), nullable=False),
        sa.Column("document_digest", sa.String(length=64), nullable=True),
        sa.Column("review_status", sa.String(length=32), nullable=False, server_default="unreviewed"),
        sa.Column("verification_status", sa.String(length=32), nullable=False, server_default="unverified"),
        sa.Column("submitted_by", sa.String(length=256), nullable=False),
        sa.Column("created_at", sa.String(length=64), nullable=False),
        sa.PrimaryKeyConstraint("notification_id"),
        sa.UniqueConstraint("dedupe_key"),
    )
    op.create_index("ix_pmay_town_notifications_dedupe", "pmay_town_notifications", ["dedupe_key"], unique=True)
    op.create_index("ix_pmay_town_notifications_state", "pmay_town_notifications", ["state_or_ut"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_pmay_town_notifications_state", table_name="pmay_town_notifications")
    op.drop_index("ix_pmay_town_notifications_dedupe", table_name="pmay_town_notifications")
    op.drop_table("pmay_town_notifications")
