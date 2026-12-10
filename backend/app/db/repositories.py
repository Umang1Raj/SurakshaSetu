"""Typed persistence repositories for canonical knowledge-base records.

Repositories flush changes into the caller's transaction and never commit or
roll back. Callers should wrap related writes in ``with session.begin():``.
Repository write errors must escape that block; do not catch and suppress
them inside it. The transaction context then rolls back the whole unit of work.
"""

from __future__ import annotations

from typing import Sequence, TypeVar

from sqlalchemy import Select, exists, func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.schemas.knowledge_base import EligibilityRuleRecord, SchemeRecord, SourceRecord

from .models import EligibilityRuleORM, SchemeORM, SourceORM

RecordT = TypeVar("RecordT", SchemeRecord, SourceRecord, EligibilityRuleRecord)
MAX_PAGE_SIZE = 100
DEFAULT_PAGE_SIZE = 50


class PersistenceError(Exception):
    """Base class for safe, domain-level persistence failures."""


class RecordNotFound(PersistenceError):
    """Raised when an update, retrieval, or deletion target is absent."""


class DuplicateRecordId(PersistenceError):
    """Raised when a record ID already exists."""


class RelatedRecordMissing(PersistenceError):
    """Raised when a required parent record does not exist."""


class RecordInUse(PersistenceError):
    """Raised when a record is referenced by another stored record."""


class InvalidPagination(PersistenceError):
    """Raised when pagination values are outside the supported range."""


def _payload(record: RecordT) -> dict[str, object]:
    # JSON mode serializes StrEnums, dates and timezone-aware datetimes in the
    # canonical JSON representation while retaining explicit and default nulls.
    return record.model_dump(mode="json")


def _raise_integrity_error(error: IntegrityError) -> None:
    detail = str(error.orig).lower()
    if "unique constraint" in detail or "primary key" in detail:
        raise DuplicateRecordId("A record with this ID already exists.") from error
    if "foreign key constraint" in detail:
        if "delete" in str(error.statement).lower():
            raise RecordInUse("The record is still referenced and cannot be deleted.") from error
        raise RelatedRecordMissing("The referenced scheme does not exist.") from error
    raise PersistenceError("The record violates a database integrity constraint.") from error


def _flush(session: Session) -> None:
    try:
        session.flush()
    except IntegrityError as error:
        _raise_integrity_error(error)


def _page_values(page: int, page_size: int) -> tuple[int, int]:
    if page < 1 or not 1 <= page_size <= MAX_PAGE_SIZE:
        raise InvalidPagination(f"page must be positive and page_size must be 1-{MAX_PAGE_SIZE}.")
    return (page - 1) * page_size, page_size


class SchemeRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create(self, record: SchemeRecord) -> SchemeRecord:
        jurisdiction = record.jurisdiction
        self.session.add(
            SchemeORM(
                scheme_id=record.scheme_id,
                name=record.name,
                jurisdiction_level=jurisdiction.level.value,
                jurisdiction_name=jurisdiction.name,
                state_or_ut_code=jurisdiction.state_or_ut_code,
                categories=[category.value for category in record.categories],
                verification_status=record.verification_status.value,
                record_version=record.record_version,
                payload=_payload(record),
            )
        )
        _flush(self.session)
        return record

    def get(self, scheme_id: str) -> SchemeRecord | None:
        row = self.session.get(SchemeORM, scheme_id)
        return SchemeRecord.model_validate(row.payload) if row else None

    def list(
        self,
        *,
        category: str | None = None,
        jurisdiction: str | None = None,
        verification_status: str | None = None,
        page: int = 1,
        page_size: int = DEFAULT_PAGE_SIZE,
    ) -> list[SchemeRecord]:
        offset, limit = _page_values(page, page_size)
        statement: Select[tuple[SchemeORM]] = select(SchemeORM)
        if category is not None:
            statement = statement.where(
                text(
                    "EXISTS (SELECT 1 FROM json_each(schemes.categories) "
                    "AS category WHERE category.value = :category)"
                )
            ).params(category=category)
        if jurisdiction is not None:
            value = jurisdiction.casefold()
            statement = statement.where(
                or_(
                    func.lower(SchemeORM.jurisdiction_name) == value,
                    func.lower(SchemeORM.jurisdiction_level) == value,
                    func.lower(SchemeORM.state_or_ut_code) == value,
                )
            )
        if verification_status is not None:
            statement = statement.where(SchemeORM.verification_status == verification_status)
        rows = self.session.scalars(
            statement.order_by(SchemeORM.scheme_id).offset(offset).limit(limit)
        ).all()
        return [SchemeRecord.model_validate(row.payload) for row in rows]

    def search(
        self,
        *,
        query: str | None = None,
        jurisdiction_level: str | None = None,
        jurisdiction_name: str | None = None,
        state_or_ut_code: str | None = None,
        categories: Sequence[str] | None = None,
        after_scheme_id: str | None = None,
        limit: int = 51,
    ) -> list[SchemeRecord]:
        """Search catalog records with ANDed jurisdiction filters and keyset paging.

        Text matching is case-insensitive substring matching over the canonical
        name, official_name, and summary values. Ordering is always scheme_id.
        """
        if not 1 <= limit <= 51:
            raise InvalidPagination("search limit must be between 1 and 51.")

        statement: Select[tuple[SchemeORM]] = select(SchemeORM)
        if query:
            needle = query.casefold().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            pattern = f"%{needle}%"
            official_name = func.json_extract(SchemeORM.payload, "$.official_name")
            summary = func.json_extract(SchemeORM.payload, "$.summary")
            statement = statement.where(
                or_(
                    func.lower(SchemeORM.name).like(pattern, escape="\\"),
                    func.lower(func.coalesce(official_name, "")).like(pattern, escape="\\"),
                    func.lower(func.coalesce(summary, "")).like(pattern, escape="\\"),
                )
            )
        if jurisdiction_level is not None:
            statement = statement.where(SchemeORM.jurisdiction_level == jurisdiction_level)
        if jurisdiction_name is not None:
            statement = statement.where(
                func.lower(SchemeORM.jurisdiction_name) == jurisdiction_name.casefold()
            )
        if state_or_ut_code is not None:
            statement = statement.where(
                func.lower(SchemeORM.state_or_ut_code) == state_or_ut_code.casefold()
            )
        if categories:
            category_items = func.json_each(SchemeORM.categories).table_valued("key", "value")
            category_match = exists(
                select(1)
                .select_from(category_items)
                .where(category_items.c.value.in_(list(categories)))
            )
            statement = statement.where(category_match)
        if after_scheme_id is not None:
            statement = statement.where(SchemeORM.scheme_id > after_scheme_id)

        rows = self.session.scalars(
            statement.order_by(SchemeORM.scheme_id).limit(limit)
        ).all()
        return [SchemeRecord.model_validate(row.payload) for row in rows]

    def update(self, record: SchemeRecord) -> SchemeRecord:
        row = self.session.get(SchemeORM, record.scheme_id)
        if row is None:
            raise RecordNotFound("Scheme does not exist.")
        jurisdiction = record.jurisdiction
        row.name = record.name
        row.jurisdiction_level = jurisdiction.level.value
        row.jurisdiction_name = jurisdiction.name
        row.state_or_ut_code = jurisdiction.state_or_ut_code
        row.categories = [category.value for category in record.categories]
        row.verification_status = record.verification_status.value
        row.record_version = record.record_version
        row.payload = _payload(record)
        _flush(self.session)
        return record

    def delete(self, scheme_id: str) -> None:
        row = self.session.get(SchemeORM, scheme_id)
        if row is None:
            raise RecordNotFound("Scheme does not exist.")
        self.session.delete(row)
        _flush(self.session)


class SourceRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create(self, record: SourceRecord) -> SourceRecord:
        jurisdiction = record.jurisdiction
        self.session.add(
            SourceORM(
                source_id=record.source_id,
                title=record.title,
                publisher=record.publisher,
                source_type=record.source_type.value,
                jurisdiction_level=jurisdiction.level.value,
                jurisdiction_name=jurisdiction.name,
                verification_status=record.verification_status.value,
                effective_from=record.effective_from,
                effective_until=record.effective_until,
                payload=_payload(record),
            )
        )
        _flush(self.session)
        return record

    def get(self, source_id: str) -> SourceRecord | None:
        row = self.session.get(SourceORM, source_id)
        return SourceRecord.model_validate(row.payload) if row else None

    def list(self, *, page: int = 1, page_size: int = DEFAULT_PAGE_SIZE) -> list[SourceRecord]:
        offset, limit = _page_values(page, page_size)
        rows = self.session.scalars(
            select(SourceORM).order_by(SourceORM.source_id).offset(offset).limit(limit)
        ).all()
        return [SourceRecord.model_validate(row.payload) for row in rows]

    def get_many(self, source_ids: Sequence[str]) -> list[SourceRecord]:
        """Load matching sources in one parameterized query and deterministic order."""
        ids = sorted(set(source_ids))
        if not ids:
            return []
        rows = self.session.scalars(
            select(SourceORM)
            .where(SourceORM.source_id.in_(ids))
            .order_by(SourceORM.source_id)
        ).all()
        return [SourceRecord.model_validate(row.payload) for row in rows]

    def list_by_ids(self, source_ids: Sequence[str]) -> list[SourceRecord]:
        """Backward-compatible alias for :meth:`get_many`."""
        return self.get_many(source_ids)

    def update(self, record: SourceRecord) -> SourceRecord:
        row = self.session.get(SourceORM, record.source_id)
        if row is None:
            raise RecordNotFound("Source does not exist.")
        jurisdiction = record.jurisdiction
        row.title = record.title
        row.publisher = record.publisher
        row.source_type = record.source_type.value
        row.jurisdiction_level = jurisdiction.level.value
        row.jurisdiction_name = jurisdiction.name
        row.verification_status = record.verification_status.value
        row.effective_from = record.effective_from
        row.effective_until = record.effective_until
        row.payload = _payload(record)
        _flush(self.session)
        return record

    def delete(self, source_id: str) -> None:
        row = self.session.get(SourceORM, source_id)
        if row is None:
            raise RecordNotFound("Source does not exist.")
        self.session.delete(row)
        _flush(self.session)


class EligibilityRuleRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create(self, record: EligibilityRuleRecord) -> EligibilityRuleRecord:
        self.session.add(self._row(record))
        _flush(self.session)
        return record

    def get(self, rule_id: str) -> EligibilityRuleRecord | None:
        row = self.session.get(EligibilityRuleORM, rule_id)
        return EligibilityRuleRecord.model_validate(row.payload) if row else None

    def list(
        self, *, scheme_id: str | None = None, page: int = 1, page_size: int = DEFAULT_PAGE_SIZE
    ) -> list[EligibilityRuleRecord]:
        offset, limit = _page_values(page, page_size)
        statement: Select[tuple[EligibilityRuleORM]] = select(EligibilityRuleORM)
        if scheme_id is not None:
            statement = statement.where(EligibilityRuleORM.scheme_id == scheme_id)
        rows = self.session.scalars(
            statement.order_by(EligibilityRuleORM.rule_id).offset(offset).limit(limit)
        ).all()
        return [EligibilityRuleRecord.model_validate(row.payload) for row in rows]

    def list_for_scheme(self, scheme_id: str) -> list[EligibilityRuleRecord]:
        return self.list(scheme_id=scheme_id)

    def update(self, record: EligibilityRuleRecord) -> EligibilityRuleRecord:
        row = self.session.get(EligibilityRuleORM, record.rule_id)
        if row is None:
            raise RecordNotFound("Eligibility rule does not exist.")
        values = self._row_values(record)
        for name, value in values.items():
            setattr(row, name, value)
        _flush(self.session)
        return record

    def delete(self, rule_id: str) -> None:
        row = self.session.get(EligibilityRuleORM, rule_id)
        if row is None:
            raise RecordNotFound("Eligibility rule does not exist.")
        self.session.delete(row)
        _flush(self.session)

    @staticmethod
    def _row_values(record: EligibilityRuleRecord) -> dict[str, object]:
        return {
            "scheme_id": record.scheme_id,
            "group_id": record.group_id,
            "group_operator": record.group_operator.value,
            "field": record.field,
            "field_type": record.field_type.value,
            "operator": record.operator.value,
            "evaluation_support": record.evaluation_support.value,
            "verification_status": record.verification_status.value,
            "effective_from": record.effective_from,
            "effective_until": record.effective_until,
            "rule_version": record.rule_version,
            "payload": _payload(record),
        }

    @classmethod
    def _row(cls, record: EligibilityRuleRecord) -> EligibilityRuleORM:
        return EligibilityRuleORM(rule_id=record.rule_id, **cls._row_values(record))
