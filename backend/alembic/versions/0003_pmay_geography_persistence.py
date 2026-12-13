"""Add PMAY-U 2.0 geographic dataset versions and records tables.

Revision ID: 0003_pmay_geography_persistence
Revises: 0002_nationwide_registry
Create Date: 2026-12-13
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0003_pmay_geography_persistence"
down_revision: Union[str, None] = "0002_nationwide_registry"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "pmay_dataset_versions",
        sa.Column("dataset_version_id", sa.String(length=128), primary_key=True),
        sa.Column("source_id", sa.String(length=64), nullable=False),
        sa.Column("source_url", sa.String(length=1000), nullable=False),
        sa.Column("source_title", sa.String(length=500), nullable=False),
        sa.Column("source_sha256", sa.String(length=64), nullable=False),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("published_at", sa.Date(), nullable=True),
        sa.Column("imported_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("imported_record_count", sa.Integer(), nullable=False),
        sa.Column("rejected_record_count", sa.Integer(), nullable=False),
        sa.Column("dataset_classification", sa.String(length=64), nullable=False),
        sa.Column("extraction_status", sa.String(length=32), nullable=False),
        sa.Column("validation_status", sa.String(length=32), nullable=False),
        sa.Column("source_verification_status", sa.String(length=32), nullable=False),
        sa.Column("dataset_schema_version", sa.String(length=32), nullable=False),
        sa.Column("data_version", sa.Integer(), nullable=False),
        sa.Column("import_summary", sa.JSON(), nullable=False),
        sa.CheckConstraint("data_version >= 1", name="ck_pmay_dv_version"),
        sa.CheckConstraint("imported_record_count >= 0", name="ck_pmay_dv_imported_cnt"),
        sa.CheckConstraint("rejected_record_count >= 0", name="ck_pmay_dv_rejected_cnt"),
        sa.UniqueConstraint("source_id", "data_version", name="uq_pmay_dv_source_version"),
        sa.UniqueConstraint("source_id", "source_sha256", name="uq_pmay_dv_source_sha256"),
    )
    op.create_index("ix_pmay_dv_source_id", "pmay_dataset_versions", ["source_id"])
    op.create_index("ix_pmay_dv_classification", "pmay_dataset_versions", ["dataset_classification"])
    op.create_index("ix_pmay_dv_verification_status", "pmay_dataset_versions", ["source_verification_status"])

    op.create_table(
        "pmay_geographic_records",
        sa.Column("geographic_record_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "dataset_version_id",
            sa.String(length=128),
            sa.ForeignKey("pmay_dataset_versions.dataset_version_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("record_key", sa.String(length=512), nullable=False),
        sa.Column("state_name", sa.String(length=200), nullable=False),
        sa.Column("state_code", sa.String(length=32), nullable=True),
        sa.Column("district_name", sa.String(length=200), nullable=True),
        sa.Column("district_code", sa.String(length=32), nullable=True),
        sa.Column("sub_district_name", sa.String(length=200), nullable=True),
        sa.Column("sub_district_code", sa.String(length=32), nullable=True),
        sa.Column("locality_name", sa.String(length=300), nullable=False),
        sa.Column("census_code", sa.String(length=32), nullable=True),
        sa.Column("ulb_code", sa.String(length=32), nullable=True),
        sa.Column("development_authority_name", sa.String(length=500), nullable=True),
        sa.Column("geographic_classification", sa.String(length=64), nullable=False),
        sa.Column("pmay_coverage_category", sa.String(length=64), nullable=True),
        sa.Column("record_validation_status", sa.String(length=32), nullable=False),
        sa.Column("unresolved_reason", sa.String(length=500), nullable=True),
        sa.Column("raw_source_attributes", sa.JSON(), nullable=False),
        sa.Column("normalized_matching_fields", sa.JSON(), nullable=False),
        sa.UniqueConstraint("dataset_version_id", "record_key", name="uq_pmay_georec_version_key"),
    )
    op.create_index("ix_pmay_georec_dv_id", "pmay_geographic_records", ["dataset_version_id"])
    op.create_index("ix_pmay_georec_census_code", "pmay_geographic_records", ["census_code"])
    op.create_index("ix_pmay_georec_ulb_code", "pmay_geographic_records", ["ulb_code"])
    op.create_index("ix_pmay_georec_admin", "pmay_geographic_records", ["state_code", "district_code", "locality_name"])
    op.create_index("ix_pmay_georec_classification", "pmay_geographic_records", ["geographic_classification"])


def downgrade() -> None:
    op.drop_index("ix_pmay_georec_classification", table_name="pmay_geographic_records")
    op.drop_index("ix_pmay_georec_admin", table_name="pmay_geographic_records")
    op.drop_index("ix_pmay_georec_ulb_code", table_name="pmay_geographic_records")
    op.drop_index("ix_pmay_georec_census_code", table_name="pmay_geographic_records")
    op.drop_index("ix_pmay_georec_dv_id", table_name="pmay_geographic_records")
    op.drop_table("pmay_geographic_records")

    op.drop_index("ix_pmay_dv_verification_status", table_name="pmay_dataset_versions")
    op.drop_index("ix_pmay_dv_classification", table_name="pmay_dataset_versions")
    op.drop_index("ix_pmay_dv_source_id", table_name="pmay_dataset_versions")
    op.drop_table("pmay_dataset_versions")
