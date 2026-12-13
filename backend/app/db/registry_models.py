"""SQLAlchemy mappings for internal nationwide research registry tables."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    JSON,
    String,
    Text,
    UniqueConstraint,
    text,
    DDL,
    event,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.schemas.knowledge_base import Category, JurisdictionLevel

from .base import Base

_CATEGORIES = ", ".join(f"'{category.value}'" for category in Category)
_JURISDICTION_LEVELS = ", ".join(f"'{level.value}'" for level in JurisdictionLevel)


class JurisdictionORM(Base):
    __tablename__ = "jurisdictions"
    __table_args__ = (
        CheckConstraint(f"level IN ({_JURISDICTION_LEVELS})", name="ck_jurisdictions_level"),
        CheckConstraint(
            "(external_code_system IS NULL) = (external_code IS NULL)",
            name="ck_jurisdictions_external_code_pair",
        ),
        CheckConstraint(
            "level != 'central' OR external_code IS NULL",
            name="ck_jurisdictions_central_has_no_external_code",
        ),
        CheckConstraint(
            "external_code_system != 'LGD' OR "
            "(external_code IS NOT NULL AND length(external_code) > 0 "
            "AND external_code NOT GLOB '*[^0-9]*')",
            name="ck_jurisdictions_lgd_numeric_code",
        ),
        UniqueConstraint("external_code_system", "external_code", name="uq_jurisdictions_external_code"),
        Index("ix_jurisdictions_level_active", "level", "is_active"),
    )

    jurisdiction_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    level: Mapped[str] = mapped_column(String(32), nullable=False)
    canonical_name: Mapped[str] = mapped_column(String(200), nullable=False)
    external_code_system: Mapped[str | None] = mapped_column(String(80))
    external_code: Mapped[str | None] = mapped_column(String(80))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    aliases: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    reference_source_url: Mapped[str] = mapped_column(String(2000), nullable=False)
    reference_retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))


class AuthorityORM(Base):
    __tablename__ = "authorities"
    __table_args__ = (
        CheckConstraint(
            "authority_type IN ('union_ministry','union_department','state_department','ut_department',"
            "'government_agency','statutory_authority','other_government_body')",
            name="ck_authorities_type",
        ),
        CheckConstraint("parent_authority_id IS NULL OR parent_authority_id != authority_id", name="ck_authorities_not_self_parent"),
        Index("ix_authorities_jurisdiction_id", "jurisdiction_id"),
        Index("ix_authorities_parent_authority_id", "parent_authority_id"),
    )

    authority_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    official_name: Mapped[str] = mapped_column(String(200), nullable=False)
    authority_type: Mapped[str] = mapped_column(String(40), nullable=False)
    jurisdiction_id: Mapped[str] = mapped_column(ForeignKey("jurisdictions.jurisdiction_id", ondelete="RESTRICT"), nullable=False)
    parent_authority_id: Mapped[str | None] = mapped_column(ForeignKey("authorities.authority_id", ondelete="RESTRICT"))
    official_website_url: Mapped[str | None] = mapped_column(String(2000))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    administrative_notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))


class PortalORM(Base):
    __tablename__ = "portals"
    __table_args__ = (
        CheckConstraint(
            "portal_type IN ('national_scheme_directory','ministry_or_department','state_or_ut_department',"
            "'government_service','application','notification_repository','document_repository','other')",
            name="ck_portals_type",
        ),
        CheckConstraint("official_domain_status IN ('unverified','verified','rejected')", name="ck_portals_domain_status"),
        CheckConstraint("availability_status IN ('unknown','available','unavailable')", name="ck_portals_availability_status"),
        CheckConstraint(
            "official_domain_status = 'unverified' OR "
            "(reviewed_at IS NOT NULL AND reviewed_by IS NOT NULL AND json_array_length(verification_evidence) > 0)",
            name="ck_portals_reviewed_domain_has_evidence",
        ),
        CheckConstraint("availability_status = 'unknown' OR last_checked_at IS NOT NULL", name="ck_portals_availability_has_check"),
        UniqueConstraint("canonical_base_url", name="uq_portals_canonical_base_url"),
        Index("ix_portals_responsible_authority_id", "responsible_authority_id"),
        Index("ix_portals_domain_status", "official_domain_status"),
        Index("ix_portals_availability_status", "availability_status"),
    )

    portal_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    portal_name: Mapped[str] = mapped_column(String(200), nullable=False)
    canonical_base_url: Mapped[str] = mapped_column(String(2000), nullable=False)
    official_domain: Mapped[str | None] = mapped_column(String(253))
    portal_type: Mapped[str] = mapped_column(String(40), nullable=False)
    responsible_authority_id: Mapped[str | None] = mapped_column(ForeignKey("authorities.authority_id", ondelete="RESTRICT"))
    official_domain_status: Mapped[str] = mapped_column(String(20), nullable=False, default="unverified")
    availability_status: Mapped[str] = mapped_column(String(20), nullable=False, default="unknown")
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_review_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verification_evidence: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewed_by: Mapped[str | None] = mapped_column(String(200))
    administrative_notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))


class PortalJurisdictionORM(Base):
    __tablename__ = "portal_jurisdictions"
    __table_args__ = (Index("ix_portal_jurisdictions_jurisdiction_id", "jurisdiction_id"),)

    portal_id: Mapped[str] = mapped_column(ForeignKey("portals.portal_id", ondelete="RESTRICT"), primary_key=True)
    jurisdiction_id: Mapped[str] = mapped_column(ForeignKey("jurisdictions.jurisdiction_id", ondelete="RESTRICT"), primary_key=True)
    scope_notes: Mapped[str | None] = mapped_column(Text)
    evidence_reference: Mapped[str | None] = mapped_column(String(1000))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))


class PortalCategoryORM(Base):
    __tablename__ = "portal_categories"
    __table_args__ = (
        CheckConstraint(f"category IN ({_CATEGORIES})", name="ck_portal_categories_canonical_category"),
        Index("ix_portal_categories_category", "category"),
    )

    portal_id: Mapped[str] = mapped_column(ForeignKey("portals.portal_id", ondelete="RESTRICT"), primary_key=True)
    category: Mapped[str] = mapped_column(String(40), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))


class ResearchTaskORM(Base):
    __tablename__ = "research_tasks"
    __table_args__ = (
        CheckConstraint(
            "task_type IN ('portal_review','jurisdiction_category_research','authority_research','source_review','follow_up')",
            name="ck_research_tasks_type",
        ),
        CheckConstraint("status IN ('open','in_progress','blocked','completed','cancelled')", name="ck_research_tasks_status"),
        CheckConstraint("priority IN ('low','normal','high','urgent')", name="ck_research_tasks_priority"),
        CheckConstraint(
            "completion_outcome IS NULL OR completion_outcome IN ('candidates_identified','no_candidates_found',"
            "'follow_up_required','source_inaccessible','evidence_insufficient')",
            name="ck_research_tasks_outcome",
        ),
        CheckConstraint("jurisdiction_id IS NOT NULL OR portal_id IS NOT NULL OR authority_id IS NOT NULL OR source_id IS NOT NULL", name="ck_research_tasks_has_scope"),
        CheckConstraint(
            "status != 'blocked' OR (blocked_reason IS NOT NULL AND blocked_reason != '')",
            name="ck_research_tasks_blocked_reason",
        ),
        CheckConstraint("status = 'blocked' OR blocked_reason IS NULL", name="ck_research_tasks_blocked_reason_only_when_blocked"),
        CheckConstraint(
            "status != 'cancelled' OR (cancelled_reason IS NOT NULL AND cancelled_reason != '')",
            name="ck_research_tasks_cancelled_reason",
        ),
        CheckConstraint("status = 'cancelled' OR cancelled_reason IS NULL", name="ck_research_tasks_cancelled_reason_only_when_cancelled"),
        CheckConstraint(
            "status != 'completed' OR (completed_at IS NOT NULL AND completion_outcome IS NOT NULL AND "
            "completion_notes IS NOT NULL AND completion_notes != '' AND "
            "completion_method IS NOT NULL AND completion_method != '' AND "
            "json_array_length(evidence_references) > 0)",
            name="ck_research_tasks_completed_metadata",
        ),
        CheckConstraint(
            "status = 'completed' OR (completed_at IS NULL AND completion_outcome IS NULL AND "
            "completion_notes IS NULL AND completion_method IS NULL AND json_array_length(evidence_references) = 0)",
            name="ck_research_tasks_completion_metadata_only_when_completed",
        ),
        CheckConstraint("category IS NULL OR category IN (" + _CATEGORIES + ")", name="ck_research_tasks_canonical_category"),
        Index("ix_research_tasks_scope_status", "jurisdiction_id", "category", "status"),
        Index("ix_research_tasks_portal_id", "portal_id"),
        Index("ix_research_tasks_authority_id", "authority_id"),
        Index("ix_research_tasks_source_id", "source_id"),
        Index("ix_research_tasks_assigned_to", "assigned_to"),
    )

    task_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    jurisdiction_id: Mapped[str | None] = mapped_column(ForeignKey("jurisdictions.jurisdiction_id", ondelete="RESTRICT"))
    category: Mapped[str | None] = mapped_column(String(40))
    portal_id: Mapped[str | None] = mapped_column(ForeignKey("portals.portal_id", ondelete="RESTRICT"))
    authority_id: Mapped[str | None] = mapped_column(ForeignKey("authorities.authority_id", ondelete="RESTRICT"))
    source_id: Mapped[str | None] = mapped_column(ForeignKey("sources.source_id", ondelete="RESTRICT"))
    task_type: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open")
    priority: Mapped[str] = mapped_column(String(20), nullable=False, default="normal")
    assigned_to: Mapped[str | None] = mapped_column(String(200))
    created_by: Mapped[str] = mapped_column(String(200), nullable=False)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completion_outcome: Mapped[str | None] = mapped_column(String(40))
    completion_notes: Mapped[str | None] = mapped_column(Text)
    completion_method: Mapped[str | None] = mapped_column(String(200))
    evidence_references: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    blocked_reason: Mapped[str | None] = mapped_column(Text)
    cancelled_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))


class CoverageAssessmentORM(Base):
    __tablename__ = "coverage_assessments"
    __table_args__ = (
        CheckConstraint(
            "status IN ('in_progress','completed_with_candidates','completed_no_candidates','blocked','recheck_due')",
            name="ck_coverage_assessments_status",
        ),
        CheckConstraint("assessment_method IS NULL OR assessment_method IN ('portal_review','document_review','manual_research','other')", name="ck_coverage_assessments_method"),
        CheckConstraint("category IN (" + _CATEGORIES + ")", name="ck_coverage_assessments_canonical_category"),
        CheckConstraint(
            "status NOT IN ('completed_with_candidates','completed_no_candidates') OR "
            "(assessment_method IS NOT NULL AND assessed_at IS NOT NULL AND json_array_length(evidence_references) > 0)",
            name="ck_coverage_assessments_completed_metadata",
        ),
        CheckConstraint("status != 'blocked' OR status_reason IS NOT NULL", name="ck_coverage_assessments_blocked_reason"),
        CheckConstraint("status = 'blocked' OR status_reason IS NULL", name="ck_coverage_assessments_status_reason_only_when_blocked"),
        Index("uq_coverage_assessments_current_scope", "jurisdiction_id", "category", unique=True, sqlite_where=text("is_current = 1")),
        Index("ix_coverage_assessments_scope_history", "jurisdiction_id", "category", "assessed_at"),
    )

    assessment_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    jurisdiction_id: Mapped[str] = mapped_column(ForeignKey("jurisdictions.jurisdiction_id", ondelete="RESTRICT"), nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(40), nullable=False)
    assessment_method: Mapped[str | None] = mapped_column(String(40))
    assessed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewed_by: Mapped[str | None] = mapped_column(String(200))
    next_review_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    evidence_references: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    assessment_notes: Mapped[str | None] = mapped_column(Text)
    status_reason: Mapped[str | None] = mapped_column(Text)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    supersedes_assessment_id: Mapped[str | None] = mapped_column(ForeignKey("coverage_assessments.assessment_id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))


class RegistryChangeEventORM(Base):
    __tablename__ = "registry_change_events"
    __table_args__ = (
        CheckConstraint("action IN ('created','updated','status_changed','scope_changed','seeded')", name="ck_registry_events_action"),
        CheckConstraint(
            "((entity_type = 'jurisdiction') AND jurisdiction_id IS NOT NULL AND authority_id IS NULL AND portal_id IS NULL AND research_task_id IS NULL AND coverage_assessment_id IS NULL) OR "
            "((entity_type = 'authority') AND jurisdiction_id IS NULL AND authority_id IS NOT NULL AND portal_id IS NULL AND research_task_id IS NULL AND coverage_assessment_id IS NULL) OR "
            "((entity_type = 'portal') AND jurisdiction_id IS NULL AND authority_id IS NULL AND portal_id IS NOT NULL AND research_task_id IS NULL AND coverage_assessment_id IS NULL) OR "
            "((entity_type = 'research_task') AND jurisdiction_id IS NULL AND authority_id IS NULL AND portal_id IS NULL AND research_task_id IS NOT NULL AND coverage_assessment_id IS NULL) OR "
            "((entity_type = 'coverage_assessment') AND jurisdiction_id IS NULL AND authority_id IS NULL AND portal_id IS NULL AND research_task_id IS NULL AND coverage_assessment_id IS NOT NULL)",
            name="ck_registry_events_exact_typed_target",
        ),
        Index("ix_registry_events_created_at", "created_at"),
        Index("ix_registry_events_actor_id", "actor_id"),
    )

    event_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    actor_id: Mapped[str] = mapped_column(String(200), nullable=False)
    action: Mapped[str] = mapped_column(String(30), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(40), nullable=False)
    jurisdiction_id: Mapped[str | None] = mapped_column(ForeignKey("jurisdictions.jurisdiction_id", ondelete="RESTRICT"))
    authority_id: Mapped[str | None] = mapped_column(ForeignKey("authorities.authority_id", ondelete="RESTRICT"))
    portal_id: Mapped[str | None] = mapped_column(ForeignKey("portals.portal_id", ondelete="RESTRICT"))
    research_task_id: Mapped[str | None] = mapped_column(ForeignKey("research_tasks.task_id", ondelete="RESTRICT"))
    coverage_assessment_id: Mapped[str | None] = mapped_column(ForeignKey("coverage_assessments.assessment_id", ondelete="RESTRICT"))
    context: Mapped[str | None] = mapped_column(Text)
    changed_fields: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    before_after: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    evidence_references: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


event.listen(
    AuthorityORM.__table__,
    "after_create",
    DDL(
        "CREATE TRIGGER trg_authorities_prevent_parent_cycle BEFORE UPDATE OF parent_authority_id ON authorities "
        "WHEN NEW.parent_authority_id IS NOT NULL BEGIN "
        "SELECT CASE WHEN EXISTS (WITH RECURSIVE ancestors(authority_id) AS ("
        "SELECT NEW.parent_authority_id UNION "
        "SELECT a.parent_authority_id FROM authorities AS a JOIN ancestors AS p ON a.authority_id = p.authority_id "
        "WHERE a.parent_authority_id IS NOT NULL) "
        "SELECT 1 FROM ancestors WHERE authority_id = NEW.authority_id) "
        "THEN RAISE(ABORT, 'authority hierarchy cycle') END; END"
    ).execute_if(dialect="sqlite"),
)
event.listen(
    ResearchTaskORM.__table__,
    "after_create",
    DDL(
        "CREATE TRIGGER trg_research_tasks_evidence_valid_insert BEFORE INSERT ON research_tasks "
        "BEGIN "
        "SELECT CASE WHEN json_valid(NEW.evidence_references) != 1 "
        "THEN RAISE(ABORT, 'research task evidence_references must be strict JSON') END; "
        "SELECT CASE WHEN COALESCE(json_type(NEW.evidence_references), '') != 'array' OR EXISTS ("
        "SELECT 1 FROM json_each(NEW.evidence_references) AS evidence "
        "WHERE evidence.type != 'text' OR evidence.value = '') "
        "THEN RAISE(ABORT, 'research task evidence_references must be an array of nonempty strings') END; "
        "END"
    ).execute_if(dialect="sqlite"),
)
event.listen(
    ResearchTaskORM.__table__,
    "after_create",
    DDL(
        "CREATE TRIGGER trg_research_tasks_evidence_valid_update BEFORE UPDATE ON research_tasks "
        "BEGIN "
        "SELECT CASE WHEN json_valid(NEW.evidence_references) != 1 "
        "THEN RAISE(ABORT, 'research task evidence_references must be strict JSON') END; "
        "SELECT CASE WHEN COALESCE(json_type(NEW.evidence_references), '') != 'array' OR EXISTS ("
        "SELECT 1 FROM json_each(NEW.evidence_references) AS evidence "
        "WHERE evidence.type != 'text' OR evidence.value = '') "
        "THEN RAISE(ABORT, 'research task evidence_references must be an array of nonempty strings') END; "
        "END"
    ).execute_if(dialect="sqlite"),
)
event.listen(
    RegistryChangeEventORM.__table__,
    "after_create",
    DDL("CREATE TRIGGER trg_registry_change_events_no_update BEFORE UPDATE ON registry_change_events BEGIN SELECT RAISE(ABORT, 'registry change events are append-only'); END").execute_if(dialect="sqlite"),
)
event.listen(
    RegistryChangeEventORM.__table__,
    "after_create",
    DDL("CREATE TRIGGER trg_registry_change_events_no_delete BEFORE DELETE ON registry_change_events BEGIN SELECT RAISE(ABORT, 'registry change events are append-only'); END").execute_if(dialect="sqlite"),
)
