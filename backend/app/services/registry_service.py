"""Domain workflows for the internal nationwide scheme research registry."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.registry_models import CoverageAssessmentORM, JurisdictionORM, PortalORM, ResearchTaskORM
from app.db.registry_repositories import RegistryConflict, RegistryNotFound, RegistryRepository
from app.schemas.knowledge_base import Category
from app.schemas.registry.models import (
    AuditAction,
    AvailabilityStatus,
    AuthorityCreate,
    CoverageAssessmentCreate,
    CoverageStatus,
    JurisdictionCreate,
    JurisdictionAlias,
    JurisdictionReferenceMetadata,
    OfficialDomainStatus,
    normalize_jurisdiction_name,
    PortalCategoryCreate,
    PortalCreate,
    PortalJurisdictionCreate,
    RegistryChangeEvent,
    ResearchTaskCreate,
    ResearchTaskStatus,
    ResearchTaskTransition,
)


class RegistryValidationError(ValueError):
    """A registry workflow violates domain rules."""


def _event(
    *,
    actor_id: str,
    action: AuditAction,
    entity_type: str,
    target_id: str,
    context: str | None = None,
    changed_fields: list[str] | None = None,
    before_after: dict[str, Any] | None = None,
    evidence: list[str] | None = None,
) -> RegistryChangeEvent:
    target_field = {
        "jurisdiction": "jurisdiction_id",
        "authority": "authority_id",
        "portal": "portal_id",
        "research_task": "research_task_id",
        "coverage_assessment": "coverage_assessment_id",
    }[entity_type]
    return RegistryChangeEvent(
        event_id=f"evt-{uuid4().hex}",
        actor_id=actor_id,
        action=action,
        entity_type=entity_type,
        **{target_field: target_id},
        context=context,
        changed_fields=changed_fields or [],
        before_after=before_after or {},
        evidence_references=evidence or [],
        created_at=datetime.now(timezone.utc),
    )


class RegistryService:
    """Coordinates registry writes and their audit events in caller transactions."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.repository = RegistryRepository(session)

    def _audit(self, event: RegistryChangeEvent) -> None:
        self.repository.add_audit_event(event)

    def create_jurisdiction(
        self, record: JurisdictionCreate, *, actor_id: str, action: AuditAction = AuditAction.CREATED,
    ) -> JurisdictionORM:
        row = self.repository.create_jurisdiction(record)
        self._audit(_event(
            actor_id=actor_id, action=action, entity_type="jurisdiction",
            target_id=record.jurisdiction_id,
            changed_fields=["level", "canonical_name", "external_code_system", "external_code", "aliases", "reference_source_url"],
        ))
        return row

    def resolve_jurisdiction(self, name_or_id: str) -> JurisdictionORM | None:
        """Resolve a stable ID, canonical name, or approved alias."""
        return self.repository.resolve_jurisdiction(name_or_id)

    def add_jurisdiction_alias(
        self, jurisdiction_id: str, alias: JurisdictionAlias, *, actor_id: str,
    ) -> JurisdictionORM:
        jurisdiction = self.repository.get_jurisdiction(jurisdiction_id)
        if jurisdiction is None:
            raise RegistryNotFound("Jurisdiction does not exist.")
        normalized_alias = normalize_jurisdiction_name(alias.name)
        current_names = [jurisdiction.canonical_name, *(item["name"] for item in jurisdiction.aliases)]
        if normalized_alias in {normalize_jurisdiction_name(name) for name in current_names}:
            raise RegistryValidationError("Alias duplicates this jurisdiction's canonical name or an existing alias.")
        matches = self.repository.find_jurisdictions_by_name(alias.name)
        if matches:
            raise RegistryConflict("Alias conflicts with another jurisdiction name or alias.")

        previous_aliases = list(jurisdiction.aliases)
        alias_payload = alias.model_dump(mode="json")
        jurisdiction.aliases = [*previous_aliases, alias_payload]
        jurisdiction.updated_at = datetime.now(timezone.utc)
        self.session.flush()
        self._audit(_event(
            actor_id=actor_id,
            action=AuditAction.UPDATED,
            entity_type="jurisdiction",
            target_id=jurisdiction_id,
            changed_fields=["aliases"],
            before_after={"alias_added": alias_payload},
            evidence=[alias.source_url],
        ))
        return jurisdiction

    def create_authority(self, record: AuthorityCreate, *, actor_id: str) -> Any:
        self._validate_authority_parent(record.authority_id, record.parent_authority_id)
        row = self.repository.create_authority(record)
        self._audit(_event(
            actor_id=actor_id, action=AuditAction.CREATED, entity_type="authority",
            target_id=record.authority_id,
            changed_fields=["official_name", "authority_type", "jurisdiction_id", "parent_authority_id", "official_website_url", "is_active"],
        ))
        return row

    def set_authority_parent(self, authority_id: str, parent_authority_id: str | None, *, actor_id: str) -> Any:
        row = self.repository.get_authority(authority_id)
        if row is None:
            raise RegistryNotFound("Authority does not exist.")
        self._validate_authority_parent(authority_id, parent_authority_id)
        previous = row.parent_authority_id
        self.repository.update_authority_parent(authority_id, parent_authority_id)
        row.updated_at = datetime.now(timezone.utc)
        self._audit(_event(
            actor_id=actor_id, action=AuditAction.UPDATED, entity_type="authority", target_id=authority_id,
            changed_fields=["parent_authority_id"], before_after={"parent_authority_id": {"before": previous, "after": parent_authority_id}},
        ))
        return row

    def _validate_authority_parent(self, authority_id: str, parent_id: str | None) -> None:
        if parent_id is None:
            return
        if authority_id == parent_id:
            raise RegistryValidationError("Authority cannot be its own parent.")
        visited: set[str] = set()
        current = parent_id
        while current is not None:
            if current == authority_id:
                raise RegistryValidationError("Authority hierarchy cannot contain a cycle.")
            if current in visited:
                raise RegistryValidationError("Existing authority hierarchy contains a cycle.")
            visited.add(current)
            parent = self.repository.get_authority(current)
            if parent is None:
                raise RegistryValidationError("Parent authority does not exist.")
            current = parent.parent_authority_id

    def create_portal(self, record: PortalCreate, *, actor_id: str) -> PortalORM:
        row = self.repository.create_portal(record)
        self._audit(_event(
            actor_id=actor_id, action=AuditAction.CREATED, entity_type="portal", target_id=record.portal_id,
            changed_fields=["portal_name", "canonical_base_url", "official_domain", "portal_type",
                            "responsible_authority_id", "official_domain_status", "availability_status"],
        ))
        return row

    def review_portal_domain(
        self, portal_id: str, *, status: OfficialDomainStatus, evidence: list[str],
        reviewed_by: str, reviewed_at: datetime, actor_id: str, reason: str,
    ) -> PortalORM:
        portal = self.repository.get_portal(portal_id)
        if portal is None:
            raise RegistryNotFound("Portal does not exist.")
        if status is not OfficialDomainStatus.UNVERIFIED and (not evidence or not reason.strip()):
            raise RegistryValidationError("Reviewed domain decisions require evidence and a reason.")
        before = portal.official_domain_status
        portal.official_domain_status = status.value
        portal.verification_evidence = list(evidence)
        portal.reviewed_by = reviewed_by
        portal.reviewed_at = reviewed_at
        portal.updated_at = datetime.now(timezone.utc)
        self.session.flush()
        self._audit(_event(
            actor_id=actor_id, action=AuditAction.STATUS_CHANGED, entity_type="portal", target_id=portal_id,
            context=reason, changed_fields=["official_domain_status", "verification_evidence", "reviewed_at", "reviewed_by"],
            before_after={"official_domain_status": {"before": before, "after": status.value}}, evidence=evidence,
        ))
        return portal

    def record_portal_availability(
        self, portal_id: str, *, status: AvailabilityStatus, checked_at: datetime,
        actor_id: str, reason: str | None = None,
    ) -> PortalORM:
        portal = self.repository.get_portal(portal_id)
        if portal is None:
            raise RegistryNotFound("Portal does not exist.")
        before = portal.availability_status
        portal.availability_status = status.value
        portal.last_checked_at = checked_at
        portal.updated_at = datetime.now(timezone.utc)
        self.session.flush()
        self._audit(_event(
            actor_id=actor_id, action=AuditAction.STATUS_CHANGED, entity_type="portal", target_id=portal_id,
            context=reason, changed_fields=["availability_status", "last_checked_at"],
            before_after={"availability_status": {"before": before, "after": status.value}},
        ))
        return portal

    def add_portal_jurisdiction(self, record: PortalJurisdictionCreate, *, actor_id: str) -> Any:
        row = self.repository.add_portal_jurisdiction(record)
        self._audit(_event(
            actor_id=actor_id, action=AuditAction.SCOPE_CHANGED, entity_type="portal", target_id=record.portal_id,
            context=record.scope_notes, changed_fields=["jurisdictions"],
            before_after={"jurisdiction_added": record.jurisdiction_id}, evidence=[record.evidence_reference] if record.evidence_reference else [],
        ))
        return row

    def add_portal_category(self, record: PortalCategoryCreate, *, actor_id: str) -> Any:
        row = self.repository.add_portal_category(record)
        self._audit(_event(
            actor_id=actor_id, action=AuditAction.SCOPE_CHANGED, entity_type="portal", target_id=record.portal_id,
            changed_fields=["categories"], before_after={"category_added": record.category.value},
        ))
        return row

    def create_task(self, record: ResearchTaskCreate) -> ResearchTaskORM:
        row = self.repository.create_task(record)
        self._audit(_event(
            actor_id=record.created_by, action=AuditAction.CREATED, entity_type="research_task", target_id=record.task_id,
            changed_fields=["status", "scope", "task_type"],
        ))
        return row

    def transition_task(self, task_id: str, transition: ResearchTaskTransition) -> ResearchTaskORM:
        row = self.repository.get_task(task_id)
        if row is None:
            raise RegistryNotFound("Research task does not exist.")
        allowed = {
            "open": {"in_progress", "blocked", "cancelled"},
            "in_progress": {"blocked", "completed", "cancelled"},
            "blocked": {"in_progress", "cancelled"},
            "completed": set(),
            "cancelled": set(),
        }
        old_status = row.status
        new_status = transition.status.value
        previous_blocked_reason = row.blocked_reason
        if new_status not in allowed[old_status]:
            raise RegistryValidationError(f"Cannot transition task from {old_status} to {new_status}.")
        if new_status == "blocked" and not (transition.reason and transition.reason.strip()):
            raise RegistryValidationError("Blocking a research task requires a reason.")
        if new_status == "cancelled" and not (transition.reason and transition.reason.strip()):
            raise RegistryValidationError("Cancelling a research task requires a reason.")
        if new_status == "completed":
            if not all((transition.completed_at, transition.completion_outcome,
                        transition.completion_notes, transition.completion_method,
                        transition.evidence_references)):
                raise RegistryValidationError("Completion requires date, outcome, method, notes, and evidence.")
            row.completed_at = transition.completed_at
            row.completion_outcome = transition.completion_outcome.value
            row.completion_notes = transition.completion_notes
            row.completion_method = transition.completion_method
            row.evidence_references = [item for item in transition.evidence_references]
        if new_status == "blocked":
            row.blocked_reason = transition.reason
        else:
            row.blocked_reason = None
        if new_status == "cancelled":
            row.cancelled_reason = transition.reason
        row.status = new_status
        row.updated_at = datetime.now(timezone.utc)
        self.session.flush()
        changed_fields = ["status"]
        before_after: dict[str, Any] = {"status": {"before": old_status, "after": new_status}}
        if new_status == "blocked":
            changed_fields.append("blocked_reason")
            before_after["blocked_reason"] = {"before": previous_blocked_reason, "after": row.blocked_reason}
        elif previous_blocked_reason is not None:
            changed_fields.append("blocked_reason")
            before_after["blocked_reason"] = {"before": previous_blocked_reason, "after": None}
        elif new_status == "cancelled":
            changed_fields.append("cancelled_reason")
        elif new_status == "completed":
            changed_fields.extend([
                "completed_at", "completion_outcome", "completion_notes", "completion_method", "evidence_references",
            ])
            before_after.update({
                "completion_outcome": {"before": None, "after": row.completion_outcome},
                "completion_method": {"before": None, "after": row.completion_method},
            })
        self._audit(_event(
            actor_id=transition.actor_id, action=AuditAction.STATUS_CHANGED, entity_type="research_task", target_id=task_id,
            context=transition.reason, changed_fields=changed_fields, before_after=before_after,
            evidence=transition.evidence_references,
        ))
        return row

    def record_coverage_assessment(self, record: CoverageAssessmentCreate, *, actor_id: str) -> CoverageAssessmentORM:
        previous = self.repository.get_current_assessment(record.jurisdiction_id, record.category.value)
        if previous is not None:
            previous.is_current = False
            previous.updated_at = datetime.now(timezone.utc)
        row = self.repository.create_assessment(
            record, supersedes_id=previous.assessment_id if previous is not None else None,
        )
        self._audit(_event(
            actor_id=actor_id, action=AuditAction.CREATED, entity_type="coverage_assessment", target_id=record.assessment_id,
            changed_fields=["status", "assessment_method", "assessed_at", "evidence_references", "assessment_notes",
                            "status_reason", "is_current", "supersedes_assessment_id"],
            before_after={"current_assessment": {
                "before": previous.assessment_id if previous is not None else None,
                "after": record.assessment_id,
            }},
            evidence=record.evidence_references,
        ))
        return row


def load_jurisdiction_reference_data(
    path: Path | None = None,
) -> tuple[JurisdictionReferenceMetadata, list[JurisdictionCreate]]:
    if path is None:
        path = Path(__file__).resolve().parents[3] / "knowledge-base" / "reference" / "jurisdictions.json"
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RegistryValidationError("Jurisdiction reference dataset could not be read as valid JSON.") from exc
    if not isinstance(document, dict):
        raise RegistryValidationError("Jurisdiction reference dataset must be a JSON object.")
    metadata_payload = document.get("metadata")
    records = document.get("jurisdictions")
    if not isinstance(metadata_payload, dict) or not isinstance(records, list) or not records:
        raise RegistryValidationError("Jurisdiction reference dataset is missing metadata or records.")
    try:
        metadata = JurisdictionReferenceMetadata.model_validate(metadata_payload)
        typed = [JurisdictionCreate.model_validate(item) for item in records]
    except Exception as exc:
        raise RegistryValidationError("Jurisdiction reference dataset contains an invalid record.") from exc
    ids = [item.jurisdiction_id for item in typed]
    codes = [(item.external_code_system, item.external_code) for item in typed if item.external_code is not None]
    counts = {level.value: sum(item.level.value == level.value for item in typed) for level in type(typed[0].level)}
    if len(ids) != len(set(ids)) or len(codes) != len(set(codes)):
        raise RegistryValidationError("Jurisdiction reference dataset contains duplicate IDs or external codes.")
    normalized_names: dict[str, str] = {}
    for record in typed:
        for name in [record.canonical_name, *(alias.name for alias in record.aliases)]:
            normalized = normalize_jurisdiction_name(name)
            previous_id = normalized_names.get(normalized)
            if previous_id is not None and previous_id != record.jurisdiction_id:
                raise RegistryValidationError("Jurisdiction reference dataset contains colliding names or aliases.")
            normalized_names[normalized] = record.jurisdiction_id
    if len(typed) != 37 or counts != {"central": 1, "state": 28, "union_territory": 8}:
        raise RegistryValidationError("Jurisdiction reference dataset must contain 1 central, 28 State, and 8 UT records.")
    if metadata.roster_counts.model_dump() != counts:
        raise RegistryValidationError("Jurisdiction reference metadata counts do not match the roster.")
    return metadata, typed


def seed_jurisdictions(session: Session, records: list[JurisdictionCreate], *, actor_id: str) -> int:
    """Insert missing reference rows without overwriting any existing metadata."""
    repository = RegistryRepository(session)
    _validate_seed_names_available(repository, records)
    by_code = {
        (row.external_code_system, row.external_code): row.jurisdiction_id
        for row in session.scalars(select(JurisdictionORM))
        if row.external_code is not None
    }
    inserted = 0
    service = RegistryService(session)
    for record in records:
        existing = repository.get_jurisdiction(record.jurisdiction_id)
        code_key = (record.external_code_system, record.external_code) if record.external_code else None
        if existing is not None:
            existing_code_key = (
                (existing.external_code_system, existing.external_code)
                if existing.external_code is not None
                else None
            )
            if (existing.level != record.level.value or
                    existing_code_key != code_key):
                raise RegistryConflict("Existing jurisdiction identity conflicts with the checked-in reference roster.")
            continue
        if code_key is not None and code_key in by_code:
            raise RegistryConflict("An external jurisdiction code is already assigned to a different internal ID.")
        service.create_jurisdiction(record, actor_id=actor_id, action=AuditAction.SEEDED)
        if code_key is not None:
            by_code[code_key] = record.jurisdiction_id
        inserted += 1
    return inserted


def check_jurisdiction_seed(session: Session, records: list[JurisdictionCreate]) -> None:
    """Raise on conflicts while leaving the session and database untouched."""
    repository = RegistryRepository(session)
    _validate_seed_names_available(repository, records)
    existing_codes = {
        (row.external_code_system, row.external_code): row.jurisdiction_id
        for row in session.scalars(select(JurisdictionORM))
        if row.external_code is not None
    }
    for record in records:
        existing = repository.get_jurisdiction(record.jurisdiction_id)
        key = (record.external_code_system, record.external_code) if record.external_code else None
        existing_key = (
            (existing.external_code_system, existing.external_code)
            if existing is not None and existing.external_code is not None
            else None
        )
        if existing is not None and (
            existing.level != record.level.value
            or existing_key != key
        ):
            raise RegistryConflict("Existing jurisdiction identity conflicts with the checked-in reference roster.")
        if key is not None and key in existing_codes and existing_codes[key] != record.jurisdiction_id:
            raise RegistryConflict("An external jurisdiction code is already assigned to a different internal ID.")


def _validate_seed_names_available(
    repository: RegistryRepository, records: list[JurisdictionCreate],
) -> None:
    for record in records:
        for name in [record.canonical_name, *(alias.name for alias in record.aliases)]:
            matches = repository.find_jurisdictions_by_name(name)
            if any(match.jurisdiction_id != record.jurisdiction_id for match in matches):
                raise RegistryConflict("A reference jurisdiction name or alias already belongs to another record.")
