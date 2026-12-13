"""Create schemes, sources and eligibility rules.

Revision ID: 0001_initial_persistence
Revises:
Create Date: 2026-12-10
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0001_initial_persistence"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "schemes",
        sa.Column("scheme_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=500), nullable=False),
        sa.Column("jurisdiction_level", sa.String(length=32), nullable=False),
        sa.Column("jurisdiction_name", sa.String(length=200), nullable=False),
        sa.Column("state_or_ut_code", sa.String(length=16), nullable=True),
        sa.Column("categories", sa.JSON(), nullable=False),
        sa.Column("verification_status", sa.String(length=32), nullable=False),
        sa.Column("record_version", sa.Integer(), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.CheckConstraint("record_version >= 1", name="ck_schemes_record_version"),
        sa.PrimaryKeyConstraint("scheme_id"),
    )
    op.create_index("ix_schemes_jurisdiction", "schemes", ["jurisdiction_level", "jurisdiction_name"])
    op.create_index("ix_schemes_verification_status", "schemes", ["verification_status"])

    op.create_table(
        "sources",
        sa.Column("source_id", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("publisher", sa.String(length=300), nullable=False),
        sa.Column("source_type", sa.String(length=64), nullable=False),
        sa.Column("jurisdiction_level", sa.String(length=32), nullable=False),
        sa.Column("jurisdiction_name", sa.String(length=200), nullable=False),
        sa.Column("verification_status", sa.String(length=32), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=True),
        sa.Column("effective_until", sa.Date(), nullable=True),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("source_id"),
    )
    op.create_index("ix_sources_publisher", "sources", ["publisher"])
    op.create_index("ix_sources_source_type", "sources", ["source_type"])
    op.create_index("ix_sources_verification_status", "sources", ["verification_status"])
    op.create_index("ix_sources_effective_dates", "sources", ["effective_from", "effective_until"])

    op.create_table(
        "eligibility_rules",
        sa.Column("rule_id", sa.String(length=64), nullable=False),
        sa.Column("scheme_id", sa.String(length=64), nullable=False),
        sa.Column("group_id", sa.String(length=64), nullable=False),
        sa.Column("group_operator", sa.String(length=16), nullable=False),
        sa.Column("field", sa.String(length=128), nullable=False),
        sa.Column("field_type", sa.String(length=32), nullable=False),
        sa.Column("operator", sa.String(length=40), nullable=False),
        sa.Column("evaluation_support", sa.String(length=24), nullable=False),
        sa.Column("verification_status", sa.String(length=32), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=True),
        sa.Column("effective_until", sa.Date(), nullable=True),
        sa.Column("rule_version", sa.Integer(), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.CheckConstraint("rule_version >= 1", name="ck_rules_rule_version"),
        sa.ForeignKeyConstraint(["scheme_id"], ["schemes.scheme_id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("rule_id"),
    )
    op.create_index("ix_rules_scheme_id", "eligibility_rules", ["scheme_id"])
    op.create_index("ix_rules_field", "eligibility_rules", ["field"])
    op.create_index("ix_rules_verification_status", "eligibility_rules", ["verification_status"])
    op.create_index("ix_rules_effective_dates", "eligibility_rules", ["effective_from", "effective_until"])


def downgrade() -> None:
    op.drop_index("ix_rules_effective_dates", table_name="eligibility_rules")
    op.drop_index("ix_rules_verification_status", table_name="eligibility_rules")
    op.drop_index("ix_rules_field", table_name="eligibility_rules")
    op.drop_index("ix_rules_scheme_id", table_name="eligibility_rules")
    op.drop_table("eligibility_rules")
    op.drop_index("ix_sources_effective_dates", table_name="sources")
    op.drop_index("ix_sources_verification_status", table_name="sources")
    op.drop_index("ix_sources_source_type", table_name="sources")
    op.drop_index("ix_sources_publisher", table_name="sources")
    op.drop_table("sources")
    op.drop_index("ix_schemes_verification_status", table_name="schemes")
    op.drop_index("ix_schemes_jurisdiction", table_name="schemes")
    op.drop_table("schemes")
