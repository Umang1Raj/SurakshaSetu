"""SQLAlchemy ORM models for PMAY-U 2.0 geographic dataset versions and records."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base


class DatasetVersionORM(Base):
    __tablename__ = "pmay_dataset_versions"
    __table_args__ = (
        CheckConstraint("data_version >= 1", name="ck_pmay_dv_version"),
        CheckConstraint("imported_record_count >= 0", name="ck_pmay_dv_imported_cnt"),
        CheckConstraint("rejected_record_count >= 0", name="ck_pmay_dv_rejected_cnt"),
        UniqueConstraint("source_id", "data_version", name="uq_pmay_dv_source_version"),
        UniqueConstraint("source_id", "source_sha256", name="uq_pmay_dv_source_sha256"),
        Index("ix_pmay_dv_source_id", "source_id"),
        Index("ix_pmay_dv_classification", "dataset_classification"),
        Index("ix_pmay_dv_verification_status", "source_verification_status"),
    )

    dataset_version_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    source_id: Mapped[str] = mapped_column(String(64), nullable=False)
    source_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    source_title: Mapped[str] = mapped_column(String(500), nullable=False)
    source_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    published_at: Mapped[date | None] = mapped_column(Date)
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    imported_record_count: Mapped[int] = mapped_column(Integer, nullable=False)
    rejected_record_count: Mapped[int] = mapped_column(Integer, nullable=False)
    dataset_classification: Mapped[str] = mapped_column(String(64), nullable=False)
    extraction_status: Mapped[str] = mapped_column(String(32), nullable=False)
    validation_status: Mapped[str] = mapped_column(String(32), nullable=False)
    source_verification_status: Mapped[str] = mapped_column(String(32), nullable=False)
    dataset_schema_version: Mapped[str] = mapped_column(String(32), nullable=False)
    data_version: Mapped[int] = mapped_column(Integer, nullable=False)
    coverage_complete: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    includes_subsequent_notifications: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    import_summary: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)

    records: Mapped[list[GeographicRecordORM]] = relationship(
        back_populates="dataset_version",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class GeographicRecordORM(Base):
    __tablename__ = "pmay_geographic_records"
    __table_args__ = (
        UniqueConstraint("dataset_version_id", "record_key", name="uq_pmay_georec_version_key"),
        Index("ix_pmay_georec_dv_id", "dataset_version_id"),
        Index("ix_pmay_georec_census_code", "census_code"),
        Index("ix_pmay_georec_ulb_code", "ulb_code"),
        Index("ix_pmay_georec_admin", "state_code", "district_code", "locality_name"),
        Index("ix_pmay_georec_classification", "geographic_classification"),
    )

    geographic_record_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_version_id: Mapped[str] = mapped_column(
        String(128),
        ForeignKey("pmay_dataset_versions.dataset_version_id", ondelete="CASCADE"),
        nullable=False,
    )
    record_key: Mapped[str] = mapped_column(String(512), nullable=False)
    state_name: Mapped[str] = mapped_column(String(200), nullable=False)
    state_code: Mapped[str | None] = mapped_column(String(32))
    district_name: Mapped[str | None] = mapped_column(String(200))
    district_code: Mapped[str | None] = mapped_column(String(32))
    sub_district_name: Mapped[str | None] = mapped_column(String(200))
    sub_district_code: Mapped[str | None] = mapped_column(String(32))
    locality_name: Mapped[str] = mapped_column(String(300), nullable=False)
    census_code: Mapped[str | None] = mapped_column(String(32))
    ulb_code: Mapped[str | None] = mapped_column(String(32))
    development_authority_name: Mapped[str | None] = mapped_column(String(500))
    geographic_classification: Mapped[str] = mapped_column(String(64), nullable=False)
    pmay_coverage_category: Mapped[str | None] = mapped_column(String(64))
    record_validation_status: Mapped[str] = mapped_column(String(32), nullable=False)
    unresolved_reason: Mapped[str | None] = mapped_column(String(500))
    raw_source_attributes: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    normalized_matching_fields: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)

    dataset_version: Mapped[DatasetVersionORM] = relationship(back_populates="records")


class TownNotificationORM(Base):
    """Persistent State/UT subsequent town notification record (always unverified on intake)."""

    __tablename__ = "pmay_town_notifications"
    __table_args__ = (
        Index("ix_pmay_town_notifications_dedupe", "dedupe_key", unique=True),
        Index("ix_pmay_town_notifications_state", "state_or_ut"),
    )

    notification_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    dedupe_key: Mapped[str] = mapped_column(String(512), nullable=False, unique=True)
    notification_number: Mapped[str] = mapped_column(String(200), nullable=False)
    issuing_authority: Mapped[str] = mapped_column(String(300), nullable=False)
    state_or_ut: Mapped[str] = mapped_column(String(128), nullable=False)
    publication_date: Mapped[str] = mapped_column(String(32), nullable=False)
    effective_date: Mapped[str] = mapped_column(String(32), nullable=False)
    town_name: Mapped[str] = mapped_column(String(300), nullable=False)
    census_code: Mapped[str | None] = mapped_column(String(32))
    ulb_code: Mapped[str | None] = mapped_column(String(32))
    geographic_classification: Mapped[str] = mapped_column(String(64), nullable=False)
    source_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    document_digest: Mapped[str | None] = mapped_column(String(64))
    review_status: Mapped[str] = mapped_column(String(32), nullable=False, default="unreviewed")
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="unverified")
    submitted_by: Mapped[str] = mapped_column(String(256), nullable=False)
    created_at: Mapped[str] = mapped_column(String(64), nullable=False)
