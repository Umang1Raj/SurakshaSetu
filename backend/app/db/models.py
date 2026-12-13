"""Typed SQLAlchemy mappings for canonical knowledge-base records."""

from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base

# Register the operational research registry, geography, and policy-review tables on the shared metadata.
from . import geography_models as geography_models  # noqa: E402,F401
from . import policy_review_models as policy_review_models  # noqa: E402,F401
from . import registry_models as registry_models  # noqa: E402,F401


class SchemeORM(Base):
    __tablename__ = "schemes"
    __table_args__ = (
        CheckConstraint("record_version >= 1", name="ck_schemes_record_version"),
        Index("ix_schemes_jurisdiction", "jurisdiction_level", "jurisdiction_name"),
        Index("ix_schemes_verification_status", "verification_status"),
    )

    scheme_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(500), nullable=False)
    jurisdiction_level: Mapped[str] = mapped_column(String(32), nullable=False)
    jurisdiction_name: Mapped[str] = mapped_column(String(200), nullable=False)
    state_or_ut_code: Mapped[str | None] = mapped_column(String(16))
    categories: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False)
    record_version: Mapped[int] = mapped_column(Integer, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)

    eligibility_rules: Mapped[list[EligibilityRuleORM]] = relationship(
        back_populates="scheme", passive_deletes=True
    )


class SourceORM(Base):
    __tablename__ = "sources"
    __table_args__ = (
        Index("ix_sources_publisher", "publisher"),
        Index("ix_sources_source_type", "source_type"),
        Index("ix_sources_verification_status", "verification_status"),
        Index("ix_sources_effective_dates", "effective_from", "effective_until"),
    )

    source_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    publisher: Mapped[str] = mapped_column(String(300), nullable=False)
    source_type: Mapped[str] = mapped_column(String(64), nullable=False)
    jurisdiction_level: Mapped[str] = mapped_column(String(32), nullable=False)
    jurisdiction_name: Mapped[str] = mapped_column(String(200), nullable=False)
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False)
    effective_from: Mapped[date | None] = mapped_column(Date)
    effective_until: Mapped[date | None] = mapped_column(Date)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)


class EligibilityRuleORM(Base):
    __tablename__ = "eligibility_rules"
    __table_args__ = (
        CheckConstraint("rule_version >= 1", name="ck_rules_rule_version"),
        Index("ix_rules_scheme_id", "scheme_id"),
        Index("ix_rules_field", "field"),
        Index("ix_rules_verification_status", "verification_status"),
        Index("ix_rules_effective_dates", "effective_from", "effective_until"),
    )

    rule_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    scheme_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("schemes.scheme_id", ondelete="RESTRICT"), nullable=False
    )
    group_id: Mapped[str] = mapped_column(String(64), nullable=False)
    group_operator: Mapped[str] = mapped_column(String(16), nullable=False)
    field: Mapped[str] = mapped_column(String(128), nullable=False)
    field_type: Mapped[str] = mapped_column(String(32), nullable=False)
    operator: Mapped[str] = mapped_column(String(40), nullable=False)
    evaluation_support: Mapped[str] = mapped_column(String(24), nullable=False)
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False)
    effective_from: Mapped[date | None] = mapped_column(Date)
    effective_until: Mapped[date | None] = mapped_column(Date)
    rule_version: Mapped[int] = mapped_column(Integer, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)

    scheme: Mapped[SchemeORM] = relationship(back_populates="eligibility_rules")
