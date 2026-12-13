"""Repositories for registry persistence; every write remains caller-transactional."""

from __future__ import annotations

from typing import Any, TypeVar

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.schemas.registry.models import (
    AuthorityCreate,
    CoverageAssessmentCreate,
    JurisdictionCreate,
    PortalCategoryCreate,
    PortalCreate,
    PortalJurisdictionCreate,
    RegistryChangeEvent,
    ResearchTaskCreate,
    normalize_jurisdiction_name,
)

from .registry_models import (
    AuthorityORM,
    CoverageAssessmentORM,
    JurisdictionORM,
    PortalCategoryORM,
    PortalJurisdictionORM,
    PortalORM,
    RegistryChangeEventORM,
    ResearchTaskORM,
)


class RegistryPersistenceError(Exception):
    """Base class for safe registry persistence errors."""


class RegistryConflict(RegistryPersistenceError):
    """A registry uniqueness or integrity constraint was violated."""


class RegistryNotFound(RegistryPersistenceError):
    """A requested registry record does not exist."""


_ModelT = TypeVar("_ModelT")


def _safe_flush(session: Session) -> None:
    try:
        session.flush()
    except IntegrityError as exc:
        raise RegistryConflict("Registry change violates a uniqueness or relationship constraint.") from exc


def _values(record: Any, *, json_fields: tuple[str, ...] = ()) -> dict[str, Any]:
    values = record.model_dump(mode="python")
    json_values = record.model_dump(mode="json")
    for field in json_fields:
        values[field] = json_values[field]
    return values


class RegistryRepository:
    """Focused internal persistence operations with no transaction ownership."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create_jurisdiction(self, record: JurisdictionCreate) -> JurisdictionORM:
        self.ensure_jurisdiction_names_available(
            [record.canonical_name, *(alias.name for alias in record.aliases)]
        )
        row = JurisdictionORM(**_values(record, json_fields=("aliases",)))
        self.session.add(row)
        _safe_flush(self.session)
        return row

    def get_jurisdiction(self, jurisdiction_id: str) -> JurisdictionORM | None:
        return self.session.get(JurisdictionORM, jurisdiction_id)

    def find_jurisdictions_by_name(self, name: str) -> list[JurisdictionORM]:
        normalized = normalize_jurisdiction_name(name)
        matches: list[JurisdictionORM] = []
        for row in self.list_jurisdictions():
            row_names = [row.canonical_name, *(alias["name"] for alias in row.aliases)]
            if any(normalize_jurisdiction_name(candidate) == normalized for candidate in row_names):
                matches.append(row)
        return matches

    def resolve_jurisdiction(self, name_or_id: str) -> JurisdictionORM | None:
        by_id = self.get_jurisdiction(name_or_id)
        if by_id is not None:
            return by_id
        matches = self.find_jurisdictions_by_name(name_or_id)
        if len(matches) > 1:
            raise RegistryConflict("Jurisdiction name or alias is ambiguous; resolve the duplicate registry entries.")
        return matches[0] if matches else None

    def ensure_jurisdiction_names_available(self, names: list[str]) -> None:
        existing_by_name: dict[str, str] = {}
        for row in self.list_jurisdictions():
            for candidate in [row.canonical_name, *(alias["name"] for alias in row.aliases)]:
                normalized = normalize_jurisdiction_name(candidate)
                previous_id = existing_by_name.get(normalized)
                if previous_id is not None and previous_id != row.jurisdiction_id:
                    raise RegistryConflict("Existing jurisdiction names or aliases are ambiguous.")
                existing_by_name[normalized] = row.jurisdiction_id
        normalized_names = [normalize_jurisdiction_name(name) for name in names]
        if len(normalized_names) != len(set(normalized_names)):
            raise RegistryConflict("Jurisdiction canonical names and aliases must be unique.")
        if any(name in existing_by_name for name in normalized_names):
            raise RegistryConflict("Jurisdiction canonical name or alias already belongs to another record.")

    def list_jurisdictions(self) -> list[JurisdictionORM]:
        return list(self.session.scalars(select(JurisdictionORM).order_by(JurisdictionORM.jurisdiction_id)))

    def create_authority(self, record: AuthorityCreate) -> AuthorityORM:
        row = AuthorityORM(**_values(record))
        self.session.add(row)
        _safe_flush(self.session)
        return row

    def get_authority(self, authority_id: str) -> AuthorityORM | None:
        return self.session.get(AuthorityORM, authority_id)

    def update_authority_parent(self, authority_id: str, parent_authority_id: str | None) -> AuthorityORM:
        row = self.get_authority(authority_id)
        if row is None:
            raise RegistryNotFound("Authority does not exist.")
        row.parent_authority_id = parent_authority_id
        _safe_flush(self.session)
        return row

    def delete_authority(self, authority_id: str) -> None:
        row = self.get_authority(authority_id)
        if row is None:
            raise RegistryNotFound("Authority does not exist.")
        self.session.delete(row)
        _safe_flush(self.session)

    def create_portal(self, record: PortalCreate) -> PortalORM:
        row = PortalORM(**_values(record, json_fields=("verification_evidence",)))
        self.session.add(row)
        _safe_flush(self.session)
        return row

    def get_portal(self, portal_id: str) -> PortalORM | None:
        return self.session.get(PortalORM, portal_id)

    def add_portal_jurisdiction(self, record: PortalJurisdictionCreate) -> PortalJurisdictionORM:
        row = PortalJurisdictionORM(**_values(record))
        self.session.add(row)
        _safe_flush(self.session)
        return row

    def list_portal_jurisdictions(self, portal_id: str) -> list[PortalJurisdictionORM]:
        return list(self.session.scalars(select(PortalJurisdictionORM).where(
            PortalJurisdictionORM.portal_id == portal_id
        ).order_by(PortalJurisdictionORM.jurisdiction_id)))

    def add_portal_category(self, record: PortalCategoryCreate) -> PortalCategoryORM:
        row = PortalCategoryORM(portal_id=record.portal_id, category=record.category.value)
        self.session.add(row)
        _safe_flush(self.session)
        return row

    def list_portal_categories(self, portal_id: str) -> list[PortalCategoryORM]:
        return list(self.session.scalars(select(PortalCategoryORM).where(
            PortalCategoryORM.portal_id == portal_id
        ).order_by(PortalCategoryORM.category)))

    def create_task(self, record: ResearchTaskCreate) -> ResearchTaskORM:
        row = ResearchTaskORM(**_values(record, json_fields=("evidence_references",)))
        self.session.add(row)
        _safe_flush(self.session)
        return row

    def get_task(self, task_id: str) -> ResearchTaskORM | None:
        return self.session.get(ResearchTaskORM, task_id)

    def create_assessment(self, record: CoverageAssessmentCreate, *, supersedes_id: str | None = None) -> CoverageAssessmentORM:
        row = CoverageAssessmentORM(
            **_values(record, json_fields=("evidence_references",)),
            is_current=True,
            supersedes_assessment_id=supersedes_id,
        )
        self.session.add(row)
        _safe_flush(self.session)
        return row

    def get_current_assessment(self, jurisdiction_id: str, category: str) -> CoverageAssessmentORM | None:
        return self.session.scalar(select(CoverageAssessmentORM).where(
            CoverageAssessmentORM.jurisdiction_id == jurisdiction_id,
            CoverageAssessmentORM.category == category,
            CoverageAssessmentORM.is_current.is_(True),
        ))

    def list_assessment_history(self, jurisdiction_id: str, category: str) -> list[CoverageAssessmentORM]:
        return list(self.session.scalars(select(CoverageAssessmentORM).where(
            CoverageAssessmentORM.jurisdiction_id == jurisdiction_id,
            CoverageAssessmentORM.category == category,
        ).order_by(CoverageAssessmentORM.created_at, CoverageAssessmentORM.assessment_id)))

    def add_audit_event(self, record: RegistryChangeEvent) -> RegistryChangeEventORM:
        row = RegistryChangeEventORM(**_values(record, json_fields=("changed_fields", "before_after", "evidence_references")))
        self.session.add(row)
        _safe_flush(self.session)
        return row

    def get_audit_event(self, event_id: str) -> RegistryChangeEventORM | None:
        return self.session.get(RegistryChangeEventORM, event_id)

    def list_audit_events(self, *, limit: int = 100) -> list[RegistryChangeEventORM]:
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        return list(self.session.scalars(select(RegistryChangeEventORM).order_by(
            RegistryChangeEventORM.created_at, RegistryChangeEventORM.event_id
        ).limit(limit)))
