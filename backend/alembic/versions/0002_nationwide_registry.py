"""Add operational nationwide scheme research registry.

Revision ID: 0002_nationwide_registry
Revises: 0001_initial_persistence
Create Date: 2026-12-11
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_nationwide_registry"
down_revision: Union[str, None] = "0001_initial_persistence"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_CATEGORIES = (
    "'agriculture','education','employment','health','housing','social_security',"
    "'women_and_child','financial_inclusion','entrepreneurship','skill_development',"
    "'disability','rural_development','other'"
)


def upgrade() -> None:
    op.create_table(
        "jurisdictions",
        sa.Column("jurisdiction_id", sa.String(length=80), nullable=False),
        sa.Column("level", sa.String(length=32), nullable=False),
        sa.Column("canonical_name", sa.String(length=200), nullable=False),
        sa.Column("external_code_system", sa.String(length=80), nullable=True),
        sa.Column("external_code", sa.String(length=80), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("aliases", sa.JSON(), nullable=False),
        sa.Column("reference_source_url", sa.String(length=2000), nullable=False),
        sa.Column("reference_retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.CheckConstraint("level IN ('central','state','union_territory')", name="ck_jurisdictions_level"),
        sa.CheckConstraint("(external_code_system IS NULL) = (external_code IS NULL)", name="ck_jurisdictions_external_code_pair"),
        sa.CheckConstraint("level != 'central' OR external_code IS NULL", name="ck_jurisdictions_central_has_no_external_code"),
        sa.CheckConstraint(
            "external_code_system != 'LGD' OR "
            "(external_code IS NOT NULL AND length(external_code) > 0 "
            "AND external_code NOT GLOB '*[^0-9]*')",
            name="ck_jurisdictions_lgd_numeric_code",
        ),
        sa.PrimaryKeyConstraint("jurisdiction_id"),
        sa.UniqueConstraint("external_code_system", "external_code", name="uq_jurisdictions_external_code"),
    )
    op.create_index("ix_jurisdictions_level_active", "jurisdictions", ["level", "is_active"])

    op.create_table(
        "authorities",
        sa.Column("authority_id", sa.String(length=80), nullable=False),
        sa.Column("official_name", sa.String(length=200), nullable=False),
        sa.Column("authority_type", sa.String(length=40), nullable=False),
        sa.Column("jurisdiction_id", sa.String(length=80), nullable=False),
        sa.Column("parent_authority_id", sa.String(length=80), nullable=True),
        sa.Column("official_website_url", sa.String(length=2000), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("administrative_notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.CheckConstraint("authority_type IN ('union_ministry','union_department','state_department','ut_department','government_agency','statutory_authority','other_government_body')", name="ck_authorities_type"),
        sa.CheckConstraint("parent_authority_id IS NULL OR parent_authority_id != authority_id", name="ck_authorities_not_self_parent"),
        sa.ForeignKeyConstraint(["jurisdiction_id"], ["jurisdictions.jurisdiction_id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["parent_authority_id"], ["authorities.authority_id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("authority_id"),
    )
    op.create_index("ix_authorities_jurisdiction_id", "authorities", ["jurisdiction_id"])
    op.create_index("ix_authorities_parent_authority_id", "authorities", ["parent_authority_id"])
    op.execute(
        "CREATE TRIGGER trg_authorities_prevent_parent_cycle BEFORE UPDATE OF parent_authority_id ON authorities "
        "WHEN NEW.parent_authority_id IS NOT NULL BEGIN "
        "SELECT CASE WHEN EXISTS (WITH RECURSIVE ancestors(authority_id) AS ("
        "SELECT NEW.parent_authority_id UNION "
        "SELECT a.parent_authority_id FROM authorities AS a JOIN ancestors AS p ON a.authority_id = p.authority_id "
        "WHERE a.parent_authority_id IS NOT NULL) "
        "SELECT 1 FROM ancestors WHERE authority_id = NEW.authority_id) "
        "THEN RAISE(ABORT, 'authority hierarchy cycle') END; END"
    )

    op.create_table(
        "portals",
        sa.Column("portal_id", sa.String(length=80), nullable=False),
        sa.Column("portal_name", sa.String(length=200), nullable=False),
        sa.Column("canonical_base_url", sa.String(length=2000), nullable=False),
        sa.Column("official_domain", sa.String(length=253), nullable=True),
        sa.Column("portal_type", sa.String(length=40), nullable=False),
        sa.Column("responsible_authority_id", sa.String(length=80), nullable=True),
        sa.Column("official_domain_status", sa.String(length=20), nullable=False),
        sa.Column("availability_status", sa.String(length=20), nullable=False),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_review_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verification_evidence", sa.JSON(), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewed_by", sa.String(length=200), nullable=True),
        sa.Column("administrative_notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.CheckConstraint("portal_type IN ('national_scheme_directory','ministry_or_department','state_or_ut_department','government_service','application','notification_repository','document_repository','other')", name="ck_portals_type"),
        sa.CheckConstraint("official_domain_status IN ('unverified','verified','rejected')", name="ck_portals_domain_status"),
        sa.CheckConstraint("availability_status IN ('unknown','available','unavailable')", name="ck_portals_availability_status"),
        sa.CheckConstraint("official_domain_status = 'unverified' OR (reviewed_at IS NOT NULL AND reviewed_by IS NOT NULL AND json_array_length(verification_evidence) > 0)", name="ck_portals_reviewed_domain_has_evidence"),
        sa.CheckConstraint("availability_status = 'unknown' OR last_checked_at IS NOT NULL", name="ck_portals_availability_has_check"),
        sa.ForeignKeyConstraint(["responsible_authority_id"], ["authorities.authority_id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("portal_id"),
        sa.UniqueConstraint("canonical_base_url", name="uq_portals_canonical_base_url"),
    )
    op.create_index("ix_portals_responsible_authority_id", "portals", ["responsible_authority_id"])
    op.create_index("ix_portals_domain_status", "portals", ["official_domain_status"])
    op.create_index("ix_portals_availability_status", "portals", ["availability_status"])

    op.create_table(
        "portal_jurisdictions",
        sa.Column("portal_id", sa.String(length=80), nullable=False),
        sa.Column("jurisdiction_id", sa.String(length=80), nullable=False),
        sa.Column("scope_notes", sa.Text(), nullable=True),
        sa.Column("evidence_reference", sa.String(length=1000), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["portal_id"], ["portals.portal_id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["jurisdiction_id"], ["jurisdictions.jurisdiction_id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("portal_id", "jurisdiction_id"),
    )
    op.create_index("ix_portal_jurisdictions_jurisdiction_id", "portal_jurisdictions", ["jurisdiction_id"])

    op.create_table(
        "portal_categories",
        sa.Column("portal_id", sa.String(length=80), nullable=False),
        sa.Column("category", sa.String(length=40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.CheckConstraint(f"category IN ({_CATEGORIES})", name="ck_portal_categories_canonical_category"),
        sa.ForeignKeyConstraint(["portal_id"], ["portals.portal_id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("portal_id", "category"),
    )
    op.create_index("ix_portal_categories_category", "portal_categories", ["category"])

    op.create_table(
        "research_tasks",
        sa.Column("task_id", sa.String(length=80), nullable=False),
        sa.Column("jurisdiction_id", sa.String(length=80), nullable=True),
        sa.Column("category", sa.String(length=40), nullable=True),
        sa.Column("portal_id", sa.String(length=80), nullable=True),
        sa.Column("authority_id", sa.String(length=80), nullable=True),
        sa.Column("source_id", sa.String(length=64), nullable=True),
        sa.Column("task_type", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("priority", sa.String(length=20), nullable=False),
        sa.Column("assigned_to", sa.String(length=200), nullable=True),
        sa.Column("created_by", sa.String(length=200), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completion_outcome", sa.String(length=40), nullable=True),
        sa.Column("completion_notes", sa.Text(), nullable=True),
        sa.Column("completion_method", sa.String(length=200), nullable=True),
        sa.Column("evidence_references", sa.JSON(), nullable=False),
        sa.Column("blocked_reason", sa.Text(), nullable=True),
        sa.Column("cancelled_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.CheckConstraint("task_type IN ('portal_review','jurisdiction_category_research','authority_research','source_review','follow_up')", name="ck_research_tasks_type"),
        sa.CheckConstraint("status IN ('open','in_progress','blocked','completed','cancelled')", name="ck_research_tasks_status"),
        sa.CheckConstraint("priority IN ('low','normal','high','urgent')", name="ck_research_tasks_priority"),
        sa.CheckConstraint("completion_outcome IS NULL OR completion_outcome IN ('candidates_identified','no_candidates_found','follow_up_required','source_inaccessible','evidence_insufficient')", name="ck_research_tasks_outcome"),
        sa.CheckConstraint("jurisdiction_id IS NOT NULL OR portal_id IS NOT NULL OR authority_id IS NOT NULL OR source_id IS NOT NULL", name="ck_research_tasks_has_scope"),
        sa.CheckConstraint("status != 'blocked' OR (blocked_reason IS NOT NULL AND blocked_reason != '')", name="ck_research_tasks_blocked_reason"),
        sa.CheckConstraint("status = 'blocked' OR blocked_reason IS NULL", name="ck_research_tasks_blocked_reason_only_when_blocked"),
        sa.CheckConstraint("status != 'cancelled' OR (cancelled_reason IS NOT NULL AND cancelled_reason != '')", name="ck_research_tasks_cancelled_reason"),
        sa.CheckConstraint("status = 'cancelled' OR cancelled_reason IS NULL", name="ck_research_tasks_cancelled_reason_only_when_cancelled"),
        sa.CheckConstraint("status != 'completed' OR (completed_at IS NOT NULL AND completion_outcome IS NOT NULL AND completion_notes IS NOT NULL AND completion_notes != '' AND completion_method IS NOT NULL AND completion_method != '' AND json_array_length(evidence_references) > 0)", name="ck_research_tasks_completed_metadata"),
        sa.CheckConstraint("status = 'completed' OR (completed_at IS NULL AND completion_outcome IS NULL AND completion_notes IS NULL AND completion_method IS NULL AND json_array_length(evidence_references) = 0)", name="ck_research_tasks_completion_metadata_only_when_completed"),
        sa.CheckConstraint(f"category IS NULL OR category IN ({_CATEGORIES})", name="ck_research_tasks_canonical_category"),
        sa.ForeignKeyConstraint(["jurisdiction_id"], ["jurisdictions.jurisdiction_id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["portal_id"], ["portals.portal_id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["authority_id"], ["authorities.authority_id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["source_id"], ["sources.source_id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("task_id"),
    )
    op.create_index("ix_research_tasks_scope_status", "research_tasks", ["jurisdiction_id", "category", "status"])
    op.create_index("ix_research_tasks_portal_id", "research_tasks", ["portal_id"])
    op.create_index("ix_research_tasks_authority_id", "research_tasks", ["authority_id"])
    op.create_index("ix_research_tasks_source_id", "research_tasks", ["source_id"])
    op.create_index("ix_research_tasks_assigned_to", "research_tasks", ["assigned_to"])
    op.execute(
        "CREATE TRIGGER trg_research_tasks_evidence_valid_insert BEFORE INSERT ON research_tasks "
        "BEGIN "
        "SELECT CASE WHEN json_valid(NEW.evidence_references) != 1 "
        "THEN RAISE(ABORT, 'research task evidence_references must be strict JSON') END; "
        "SELECT CASE WHEN COALESCE(json_type(NEW.evidence_references), '') != 'array' OR EXISTS ("
        "SELECT 1 FROM json_each(NEW.evidence_references) AS evidence "
        "WHERE evidence.type != 'text' OR evidence.value = '') "
        "THEN RAISE(ABORT, 'research task evidence_references must be an array of nonempty strings') END; "
        "END"
    )
    op.execute(
        "CREATE TRIGGER trg_research_tasks_evidence_valid_update BEFORE UPDATE ON research_tasks "
        "BEGIN "
        "SELECT CASE WHEN json_valid(NEW.evidence_references) != 1 "
        "THEN RAISE(ABORT, 'research task evidence_references must be strict JSON') END; "
        "SELECT CASE WHEN COALESCE(json_type(NEW.evidence_references), '') != 'array' OR EXISTS ("
        "SELECT 1 FROM json_each(NEW.evidence_references) AS evidence "
        "WHERE evidence.type != 'text' OR evidence.value = '') "
        "THEN RAISE(ABORT, 'research task evidence_references must be an array of nonempty strings') END; "
        "END"
    )

    op.create_table(
        "coverage_assessments",
        sa.Column("assessment_id", sa.String(length=80), nullable=False),
        sa.Column("jurisdiction_id", sa.String(length=80), nullable=False),
        sa.Column("category", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("assessment_method", sa.String(length=40), nullable=True),
        sa.Column("assessed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewed_by", sa.String(length=200), nullable=True),
        sa.Column("next_review_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("evidence_references", sa.JSON(), nullable=False),
        sa.Column("assessment_notes", sa.Text(), nullable=True),
        sa.Column("status_reason", sa.Text(), nullable=True),
        sa.Column("is_current", sa.Boolean(), nullable=False),
        sa.Column("supersedes_assessment_id", sa.String(length=80), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.CheckConstraint("status IN ('in_progress','completed_with_candidates','completed_no_candidates','blocked','recheck_due')", name="ck_coverage_assessments_status"),
        sa.CheckConstraint("assessment_method IS NULL OR assessment_method IN ('portal_review','document_review','manual_research','other')", name="ck_coverage_assessments_method"),
        sa.CheckConstraint(f"category IN ({_CATEGORIES})", name="ck_coverage_assessments_canonical_category"),
        sa.CheckConstraint("status NOT IN ('completed_with_candidates','completed_no_candidates') OR (assessment_method IS NOT NULL AND assessed_at IS NOT NULL AND json_array_length(evidence_references) > 0)", name="ck_coverage_assessments_completed_metadata"),
        sa.CheckConstraint("status != 'blocked' OR status_reason IS NOT NULL", name="ck_coverage_assessments_blocked_reason"),
        sa.CheckConstraint("status = 'blocked' OR status_reason IS NULL", name="ck_coverage_assessments_status_reason_only_when_blocked"),
        sa.ForeignKeyConstraint(["jurisdiction_id"], ["jurisdictions.jurisdiction_id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["supersedes_assessment_id"], ["coverage_assessments.assessment_id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("assessment_id"),
    )
    op.create_index("uq_coverage_assessments_current_scope", "coverage_assessments", ["jurisdiction_id", "category"], unique=True, sqlite_where=sa.text("is_current = 1"))
    op.create_index("ix_coverage_assessments_scope_history", "coverage_assessments", ["jurisdiction_id", "category", "assessed_at"])

    op.create_table(
        "registry_change_events",
        sa.Column("event_id", sa.String(length=80), nullable=False),
        sa.Column("actor_id", sa.String(length=200), nullable=False),
        sa.Column("action", sa.String(length=30), nullable=False),
        sa.Column("entity_type", sa.String(length=40), nullable=False),
        sa.Column("jurisdiction_id", sa.String(length=80), nullable=True),
        sa.Column("authority_id", sa.String(length=80), nullable=True),
        sa.Column("portal_id", sa.String(length=80), nullable=True),
        sa.Column("research_task_id", sa.String(length=80), nullable=True),
        sa.Column("coverage_assessment_id", sa.String(length=80), nullable=True),
        sa.Column("context", sa.Text(), nullable=True),
        sa.Column("changed_fields", sa.JSON(), nullable=False),
        sa.Column("before_after", sa.JSON(), nullable=False),
        sa.Column("evidence_references", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("action IN ('created','updated','status_changed','scope_changed','seeded')", name="ck_registry_events_action"),
        sa.CheckConstraint("((entity_type = 'jurisdiction') AND jurisdiction_id IS NOT NULL AND authority_id IS NULL AND portal_id IS NULL AND research_task_id IS NULL AND coverage_assessment_id IS NULL) OR ((entity_type = 'authority') AND jurisdiction_id IS NULL AND authority_id IS NOT NULL AND portal_id IS NULL AND research_task_id IS NULL AND coverage_assessment_id IS NULL) OR ((entity_type = 'portal') AND jurisdiction_id IS NULL AND authority_id IS NULL AND portal_id IS NOT NULL AND research_task_id IS NULL AND coverage_assessment_id IS NULL) OR ((entity_type = 'research_task') AND jurisdiction_id IS NULL AND authority_id IS NULL AND portal_id IS NULL AND research_task_id IS NOT NULL AND coverage_assessment_id IS NULL) OR ((entity_type = 'coverage_assessment') AND jurisdiction_id IS NULL AND authority_id IS NULL AND portal_id IS NULL AND research_task_id IS NULL AND coverage_assessment_id IS NOT NULL)", name="ck_registry_events_exact_typed_target"),
        sa.ForeignKeyConstraint(["jurisdiction_id"], ["jurisdictions.jurisdiction_id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["authority_id"], ["authorities.authority_id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["portal_id"], ["portals.portal_id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["research_task_id"], ["research_tasks.task_id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["coverage_assessment_id"], ["coverage_assessments.assessment_id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("event_id"),
    )
    op.create_index("ix_registry_events_created_at", "registry_change_events", ["created_at"])
    op.create_index("ix_registry_events_actor_id", "registry_change_events", ["actor_id"])

    op.execute("CREATE TRIGGER trg_registry_change_events_no_update BEFORE UPDATE ON registry_change_events BEGIN SELECT RAISE(ABORT, 'registry change events are append-only'); END")
    op.execute("CREATE TRIGGER trg_registry_change_events_no_delete BEFORE DELETE ON registry_change_events BEGIN SELECT RAISE(ABORT, 'registry change events are append-only'); END")


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_research_tasks_evidence_valid_update")
    op.execute("DROP TRIGGER IF EXISTS trg_research_tasks_evidence_valid_insert")
    op.execute("DROP TRIGGER IF EXISTS trg_registry_change_events_no_delete")
    op.execute("DROP TRIGGER IF EXISTS trg_registry_change_events_no_update")
    op.drop_index("ix_registry_events_actor_id", table_name="registry_change_events")
    op.drop_index("ix_registry_events_created_at", table_name="registry_change_events")
    op.drop_table("registry_change_events")
    op.drop_index("ix_coverage_assessments_scope_history", table_name="coverage_assessments")
    op.drop_index("uq_coverage_assessments_current_scope", table_name="coverage_assessments")
    op.drop_table("coverage_assessments")
    op.drop_index("ix_research_tasks_assigned_to", table_name="research_tasks")
    op.drop_index("ix_research_tasks_authority_id", table_name="research_tasks")
    op.drop_index("ix_research_tasks_source_id", table_name="research_tasks")
    op.drop_index("ix_research_tasks_portal_id", table_name="research_tasks")
    op.drop_index("ix_research_tasks_scope_status", table_name="research_tasks")
    op.drop_table("research_tasks")
    op.drop_index("ix_portal_categories_category", table_name="portal_categories")
    op.drop_table("portal_categories")
    op.drop_index("ix_portal_jurisdictions_jurisdiction_id", table_name="portal_jurisdictions")
    op.drop_table("portal_jurisdictions")
    op.drop_index("ix_portals_availability_status", table_name="portals")
    op.drop_index("ix_portals_domain_status", table_name="portals")
    op.drop_index("ix_portals_responsible_authority_id", table_name="portals")
    op.drop_table("portals")
    op.drop_index("ix_authorities_parent_authority_id", table_name="authorities")
    op.drop_index("ix_authorities_jurisdiction_id", table_name="authorities")
    op.execute("DROP TRIGGER IF EXISTS trg_authorities_prevent_parent_cycle")
    op.drop_table("authorities")
    op.drop_index("ix_jurisdictions_level_active", table_name="jurisdictions")
    op.drop_table("jurisdictions")
