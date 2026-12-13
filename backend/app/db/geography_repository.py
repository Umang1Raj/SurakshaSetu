"""SQLAlchemy repository for versioned PMAY-U 2.0 geographic datasets."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .geography_models import DatasetVersionORM, GeographicRecordORM


class GeographicRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_version_by_digest(self, source_id: str, source_sha256: str) -> DatasetVersionORM | None:
        stmt = select(DatasetVersionORM).where(
            DatasetVersionORM.source_id == source_id,
            DatasetVersionORM.source_sha256 == source_sha256,
        )
        return self.session.scalar(stmt)

    def get_version(self, source_id: str, data_version: int) -> DatasetVersionORM | None:
        stmt = select(DatasetVersionORM).where(
            DatasetVersionORM.source_id == source_id,
            DatasetVersionORM.data_version == data_version,
        )
        return self.session.scalar(stmt)

    def get_latest_version(self, source_id: str) -> DatasetVersionORM | None:
        stmt = (
            select(DatasetVersionORM)
            .where(DatasetVersionORM.source_id == source_id)
            .order_by(DatasetVersionORM.data_version.desc())
            .limit(1)
        )
        return self.session.scalar(stmt)

    def next_version_number(self, source_id: str) -> int:
        stmt = select(func.max(DatasetVersionORM.data_version)).where(
            DatasetVersionORM.source_id == source_id
        )
        current = self.session.scalar(stmt)
        return 1 if current is None else int(current) + 1

    def list_versions(self, source_id: str) -> list[DatasetVersionORM]:
        stmt = (
            select(DatasetVersionORM)
            .where(DatasetVersionORM.source_id == source_id)
            .order_by(DatasetVersionORM.data_version.asc())
        )
        return list(self.session.scalars(stmt).all())

    def list_latest_versions(self) -> list[DatasetVersionORM]:
        subq = (
            select(
                DatasetVersionORM.source_id,
                func.max(DatasetVersionORM.data_version).label("max_ver"),
            )
            .group_by(DatasetVersionORM.source_id)
            .subquery()
        )
        stmt = select(DatasetVersionORM).join(
            subq,
            (DatasetVersionORM.source_id == subq.c.source_id)
            & (DatasetVersionORM.data_version == subq.c.max_ver),
        )
        return list(self.session.scalars(stmt).all())

    def create_version_with_records(
        self,
        version: DatasetVersionORM,
        records: list[GeographicRecordORM],
    ) -> DatasetVersionORM:
        self.session.add(version)
        if records:
            self.session.add_all(records)
        self.session.flush()
        return version

    def get_records_for_versions(self, dataset_version_ids: list[str]) -> list[GeographicRecordORM]:
        if not dataset_version_ids:
            return []
        stmt = select(GeographicRecordORM).where(
            GeographicRecordORM.dataset_version_id.in_(dataset_version_ids)
        )
        return list(self.session.scalars(stmt).all())

    def query_records(
        self,
        dataset_version_ids: list[str],
        *,
        census_code: str | None = None,
        ulb_code: str | None = None,
    ) -> list[GeographicRecordORM]:
        if not dataset_version_ids:
            return []
        stmt = select(GeographicRecordORM).where(
            GeographicRecordORM.dataset_version_id.in_(dataset_version_ids)
        )
        if census_code is not None:
            stmt = stmt.where(GeographicRecordORM.census_code == census_code)
        if ulb_code is not None:
            stmt = stmt.where(GeographicRecordORM.ulb_code == ulb_code)
        return list(self.session.scalars(stmt).all())
