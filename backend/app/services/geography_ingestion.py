"""Reusable, version-preserving geographic data ingestion for PMAY-U 2.0."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
from hashlib import sha256
import pathlib
import re
from typing import Any, Iterable
import xml.etree.ElementTree as ET
import zipfile

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.geography_models import DatasetVersionORM, GeographicRecordORM
from app.db.geography_repository import GeographicRepository

from app.schemas.geography import (
    GeographicClassification,
    GeographicSourceMetadata,
    GeographicVerificationStatus,
    IngestionSummary,
    IngestionValidationError,
    NormalizedGeographicRecord,
)


class PmayDatasetKind(StrEnum):
    STATUTORY_TOWNS = "statutory_towns"
    PLANNING_AREAS = "planning_areas"
    SUBSEQUENT_NOTIFICATIONS = "subsequent_notifications"


def _clean_cell(value: Any) -> str:
    if value is None:
        return ""
    return " ".join(str(value).strip().split())


def _normalize_name(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip().lower())


def _classify_authority(authority_name: str) -> GeographicClassification:
    lowered = authority_name.lower()
    if "industrial" in lowered:
        return GeographicClassification.INDUSTRIAL_DEVELOPMENT_AUTHORITY
    if "special area" in lowered:
        return GeographicClassification.SPECIAL_AREA_DEVELOPMENT_AUTHORITY
    if "urban development" in lowered:
        return GeographicClassification.URBAN_DEVELOPMENT_AUTHORITY
    if "development" in lowered:
        return GeographicClassification.NOTIFIED_DEVELOPMENT_AREA
    return GeographicClassification.NOTIFIED_PLANNING_AREA


def read_xlsx_rows(path: pathlib.Path, *, sheet_name: str | None = None) -> list[dict[str, str]]:
    """Read an XLSX sheet into row dicts using stdlib zipfile + ElementTree."""
    ns = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    try:
        archive = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as exc:
        raise ValueError(f"Malformed XLSX workbook {path.name}: {exc}") from exc

    with archive:
        try:
            shared: list[str] = []
            if "xl/sharedStrings.xml" in archive.namelist():
                s_root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
                for si in s_root.findall("s:si", ns):
                    shared.append(
                        "".join(t.text or "" for t in si.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t"))
                    )
            if "xl/workbook.xml" not in archive.namelist():
                raise ValueError(f"Malformed XLSX workbook {path.name}: missing xl/workbook.xml")
            wb_root = ET.fromstring(archive.read("xl/workbook.xml"))
            sheets = [sh.attrib["name"] for sh in wb_root.findall(".//s:sheet", ns)]
            if not sheets:
                raise ValueError(f"Malformed XLSX workbook {path.name}: no worksheets found")
            target_idx = 1
            if sheet_name is not None:
                if sheet_name not in sheets:
                    raise ValueError(f"Sheet {sheet_name!r} not found in {path.name}")
                target_idx = sheets.index(sheet_name) + 1
            sheet_xml = f"xl/worksheets/sheet{target_idx}.xml"
            if sheet_xml not in archive.namelist():
                raise ValueError(f"Malformed XLSX workbook {path.name}: missing {sheet_xml}")
            rows_xml = ET.fromstring(archive.read(sheet_xml)).findall(".//s:row", ns)
        except (ET.ParseError, KeyError, ValueError) as exc:
            if isinstance(exc, ValueError):
                raise
            raise ValueError(f"Malformed XLSX XML in {path.name}: {exc}") from exc

        if not rows_xml:
            return []

        def _row_values(row_el: ET.Element) -> list[str]:
            vals: list[str] = []
            for cell in row_el.findall("s:c", ns):
                cell_type = cell.attrib.get("t")
                val_el = cell.find("s:v", ns)
                if val_el is None or val_el.text is None:
                    vals.append("")
                elif cell_type == "s":
                    vals.append(_clean_cell(shared[int(val_el.text)]))
                else:
                    vals.append(_clean_cell(val_el.text))
            return vals

        headers = [_clean_cell(h) for h in _row_values(rows_xml[0])]
        records: list[dict[str, str]] = []
        for row_el in rows_xml[1:]:
            values = _row_values(row_el)
            if not any(values):
                continue
            row_dict = {
                headers[i]: values[i] if i < len(values) else ""
                for i in range(len(headers))
                if headers[i]
            }
            records.append(row_dict)
        return records


@dataclass
class DatasetVersionEntry:
    metadata: GeographicSourceMetadata
    records: tuple[NormalizedGeographicRecord, ...]
    summary: IngestionSummary


@dataclass
class GeographicDatasetStore:
    """In-memory versioned store that preserves historical source versions."""

    versions_by_source_id: dict[str, list[DatasetVersionEntry]] = field(default_factory=dict)
    lgd_records: dict[str, list[NormalizedGeographicRecord]] = field(default_factory=dict)

    def has_digest(self, source_id: str, source_digest: str) -> DatasetVersionEntry | None:
        for entry in self.versions_by_source_id.get(source_id, ()):
            if entry.metadata.source_digest == source_digest:
                return entry
        return None

    def latest_pmay_entries(self) -> list[DatasetVersionEntry]:
        return [entries[-1] for entries in self.versions_by_source_id.values() if entries]

    def all_pmay_records(self) -> list[NormalizedGeographicRecord]:
        records: list[NormalizedGeographicRecord] = []
        for entry in self.latest_pmay_entries():
            records.extend(entry.records)
        return records


def ingest_pmay_rows(
    rows: Iterable[dict[str, Any]],
    *,
    dataset_kind: PmayDatasetKind,
    metadata: GeographicSourceMetadata,
    store: GeographicDatasetStore | None = None,
) -> tuple[list[NormalizedGeographicRecord], IngestionSummary]:
    """Normalize PMAY geographic rows, preserving raw values and version history."""
    if store is not None:
        existing = store.has_digest(metadata.source_id, metadata.source_digest)
        if existing is not None:
            summary = existing.summary.model_copy(update={"skipped_as_idempotent": True})
            return list(existing.records), summary

    normalized: list[NormalizedGeographicRecord] = []
    errors: list[IngestionValidationError] = []
    seen_keys: dict[str, NormalizedGeographicRecord] = {}
    duplicate_count = 0
    conflict_count = 0
    unresolved_count = 0
    total_rows = 0

    for row_num, raw_row in enumerate(rows, start=1):
        total_rows += 1
        cleaned = {_clean_cell(k): _clean_cell(v) for k, v in raw_row.items()}
        state_name = cleaned.get("State Name") or cleaned.get("State") or ""
        state_code = cleaned.get("State Code") or None
        district_name = cleaned.get("District Name") or None
        district_code = cleaned.get("District Code") or None
        sub_district_name = cleaned.get("Sub District Name") or None
        sub_district_code = cleaned.get("Sub District Code") or None
        locality_name = (
            cleaned.get("Village/Town Name")
            or cleaned.get("Town Name")
            or cleaned.get("Town  Name")
            or ""
        )
        census_code = (
            cleaned.get("Village/Town Code")
            or cleaned.get("Town Code")
            or None
        )
        authority_name = cleaned.get("Name of Development Authorities") or None

        if not state_name or not locality_name:
            errors.append(
                IngestionValidationError(
                    row_number=row_num,
                    error_code="missing_required_location_name",
                    message="Row is missing state_name or locality_name",
                    raw_row=dict(raw_row),
                )
            )
            continue

        unresolved_reasons: list[str] = []
        if not state_code:
            unresolved_reasons.append("missing_state_code")
        if not district_code:
            unresolved_reasons.append("missing_district_code")
        if not census_code:
            unresolved_reasons.append("missing_census_code")

        if dataset_kind is PmayDatasetKind.STATUTORY_TOWNS:
            classification = GeographicClassification.CENSUS_2011_STATUTORY_TOWN
            coverage_cat = "statutory_town"
        elif dataset_kind is PmayDatasetKind.SUBSEQUENT_NOTIFICATIONS:
            classification = GeographicClassification.SUBSEQUENTLY_NOTIFIED_TOWN
            coverage_cat = "subsequently_notified_town"
        else:
            classification = _classify_authority(authority_name or "")
            coverage_cat = "planning_or_development_area"

        status = metadata.verification_status
        if unresolved_reasons:
            classification = GeographicClassification.UNRESOLVED_LOCATION
            status = GeographicVerificationStatus.UNRESOLVED
            unresolved_count += 1

        record_key = "|".join([
            dataset_kind.value,
            state_code or _normalize_name(state_name),
            district_code or _normalize_name(district_name or ""),
            census_code or _normalize_name(locality_name),
            _normalize_name(authority_name or ""),
        ])

        record = NormalizedGeographicRecord(
            record_key=record_key,
            state_name=state_name,
            state_code=state_code,
            district_name=district_name,
            district_code=district_code,
            sub_district_name=sub_district_name,
            sub_district_code=sub_district_code,
            locality_name=locality_name,
            census_code=census_code,
            ulb_code=cleaned.get("ULB Code") or None,
            development_authority_name=authority_name,
            classification=classification,
            pmay_coverage_category=coverage_cat,
            source_metadata=metadata,
            verification_status=status,
            raw_source_values=dict(raw_row),
            unresolved_reason=",".join(unresolved_reasons) if unresolved_reasons else None,
        )

        if record_key in seen_keys:
            prev = seen_keys[record_key]
            if (
                _normalize_name(prev.locality_name) != _normalize_name(record.locality_name)
                or prev.district_code != record.district_code
                or prev.state_code != record.state_code
            ):
                conflict_count += 1
                record = record.model_copy(
                    update={
                        "verification_status": GeographicVerificationStatus.CONFLICTING,
                        "unresolved_reason": "conflicting_duplicate_record",
                    }
                )
            else:
                duplicate_count += 1
                continue

        seen_keys[record_key] = record
        normalized.append(record)

    summary = IngestionSummary(
        source_id=metadata.source_id,
        data_version=metadata.data_version,
        source_digest=metadata.source_digest,
        total_rows_read=total_rows,
        normalized_records=len(normalized),
        unresolved_records=unresolved_count,
        duplicate_records=duplicate_count,
        conflicting_records=conflict_count,
        skipped_as_idempotent=False,
        validation_errors=errors,
    )

    if store is not None:
        store.versions_by_source_id.setdefault(metadata.source_id, []).append(
            DatasetVersionEntry(metadata=metadata, records=tuple(normalized), summary=summary)
        )

    return normalized, summary


def ingest_pmay_xlsx(
    path: pathlib.Path,
    *,
    dataset_kind: PmayDatasetKind,
    source_id: str,
    source_url: str,
    retrieved_at: Any,
    data_version: int = 1,
    published_at: Any = None,
    effective_from: Any = None,
    effective_until: Any = None,
    verification_status: GeographicVerificationStatus = GeographicVerificationStatus.UNVERIFIED,
    last_checked_at: Any = None,
    sheet_name: str | None = None,
    store: GeographicDatasetStore | None = None,
) -> tuple[list[NormalizedGeographicRecord], IngestionSummary]:
    """Ingest an official PMAY Excel file, computing SHA-256 and preserving metadata."""
    digest = sha256(path.read_bytes()).hexdigest()
    metadata = GeographicSourceMetadata(
        source_id=source_id,
        source_url=source_url,
        retrieved_at=retrieved_at,
        published_at=published_at,
        effective_from=effective_from,
        effective_until=effective_until,
        data_version=data_version,
        source_digest=digest,
        verification_status=verification_status,
        last_checked_at=last_checked_at,
    )
    rows = read_xlsx_rows(path, sheet_name=sheet_name)
    return ingest_pmay_rows(rows, dataset_kind=dataset_kind, metadata=metadata, store=store)


def ingest_lgd_ulb_rows(
    rows: Iterable[dict[str, Any]],
    *,
    metadata: GeographicSourceMetadata,
    store: GeographicDatasetStore,
) -> list[NormalizedGeographicRecord]:
    """Ingest supporting LGD ULB identity records (never overrides PMAY coverage)."""
    ingested: list[NormalizedGeographicRecord] = []
    for raw_row in rows:
        cleaned = {_clean_cell(k): _clean_cell(v) for k, v in raw_row.items()}
        state_name = cleaned.get("State Name") or ""
        locality_name = cleaned.get("ULB Name") or cleaned.get("Local Body Name") or ""
        ulb_code = cleaned.get("ULB Code") or cleaned.get("Local Body Code") or None
        if not state_name or not locality_name or not ulb_code:
            continue
        record = NormalizedGeographicRecord(
            record_key=f"lgd|{ulb_code}",
            state_name=state_name,
            state_code=cleaned.get("State Code") or None,
            district_name=cleaned.get("District Name") or None,
            district_code=cleaned.get("District Code") or None,
            locality_name=locality_name,
            ulb_code=ulb_code,
            classification=GeographicClassification.LGD_ULB_IDENTITY,
            pmay_coverage_category=None,
            source_metadata=metadata,
            verification_status=metadata.verification_status,
            raw_source_values=dict(raw_row),
        )
        ingested.append(record)
    store.lgd_records[metadata.source_id] = ingested
    return ingested


def _orm_to_normalized(row: GeographicRecordORM, metadata: GeographicSourceMetadata) -> NormalizedGeographicRecord:
    return NormalizedGeographicRecord(
        record_key=row.record_key,
        state_name=row.state_name,
        state_code=row.state_code,
        district_name=row.district_name,
        district_code=row.district_code,
        sub_district_name=row.sub_district_name,
        sub_district_code=row.sub_district_code,
        locality_name=row.locality_name,
        census_code=row.census_code,
        ulb_code=row.ulb_code,
        development_authority_name=row.development_authority_name,
        classification=GeographicClassification(row.geographic_classification),
        pmay_coverage_category=row.pmay_coverage_category,
        source_metadata=metadata,
        verification_status=GeographicVerificationStatus(row.record_validation_status),
        raw_source_values=dict(row.raw_source_attributes),
        unresolved_reason=row.unresolved_reason,
    )


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _version_orm_to_metadata(ver: DatasetVersionORM) -> GeographicSourceMetadata:
    return GeographicSourceMetadata(
        source_id=ver.source_id,
        source_title=ver.source_title,
        source_url=ver.source_url,
        retrieved_at=_as_utc(ver.retrieved_at),  # type: ignore[arg-type]
        published_at=ver.published_at,
        data_version=ver.data_version,
        source_digest=ver.source_sha256,
        verification_status=GeographicVerificationStatus(ver.source_verification_status),
        last_checked_at=_as_utc(ver.last_checked_at),
        coverage_complete=bool(ver.coverage_complete),
        includes_subsequent_notifications=bool(ver.includes_subsequent_notifications),
    )


def ingest_pmay_rows_to_db(
    session: Session,
    rows: Iterable[dict[str, Any]],
    *,
    dataset_kind: PmayDatasetKind,
    metadata: GeographicSourceMetadata,
    imported_at: datetime | None = None,
) -> tuple[list[NormalizedGeographicRecord], IngestionSummary]:
    """Persist normalized PMAY geographic rows atomically with historical versioning."""
    repo = GeographicRepository(session)
    existing = repo.get_version_by_digest(metadata.source_id, metadata.source_digest)
    if existing is not None:
        existing_meta = _version_orm_to_metadata(existing)
        existing_records = [_orm_to_normalized(r, existing_meta) for r in existing.records]
        summary = IngestionSummary.model_validate(existing.import_summary).model_copy(
            update={"skipped_as_idempotent": True}
        )
        return existing_records, summary

    next_ver = repo.next_version_number(metadata.source_id)
    effective_meta = metadata.model_copy(update={"data_version": next_ver})
    records, summary = ingest_pmay_rows(rows, dataset_kind=dataset_kind, metadata=effective_meta, store=None)
    if summary.total_rows_read == 0:
        raise ValueError(f"Empty geographic input for source {metadata.source_id}")

    now = imported_at or datetime.now(timezone.utc)
    dv_id = f"{effective_meta.source_id}:v{effective_meta.data_version}"
    val_status = (
        "invalid"
        if summary.validation_errors
        else ("unresolved" if summary.unresolved_records or summary.conflicting_records else "valid")
    )
    dv_orm = DatasetVersionORM(
        dataset_version_id=dv_id,
        source_id=effective_meta.source_id,
        source_url=effective_meta.source_url,
        source_title=effective_meta.source_title,
        source_sha256=effective_meta.source_digest,
        retrieved_at=effective_meta.retrieved_at,
        published_at=effective_meta.published_at,
        imported_at=now,
        last_checked_at=effective_meta.last_checked_at,
        imported_record_count=summary.normalized_records,
        rejected_record_count=len(summary.validation_errors),
        dataset_classification=dataset_kind.value,
        extraction_status="extracted",
        validation_status=val_status,
        source_verification_status=effective_meta.verification_status.value,
        dataset_schema_version="1.0",
        data_version=effective_meta.data_version,
        coverage_complete=effective_meta.coverage_complete,
        includes_subsequent_notifications=effective_meta.includes_subsequent_notifications,
        import_summary=summary.model_dump(mode="json"),
    )
    rec_orms = [
        GeographicRecordORM(
            dataset_version_id=dv_id,
            record_key=rec.record_key,
            state_name=rec.state_name,
            state_code=rec.state_code,
            district_name=rec.district_name,
            district_code=rec.district_code,
            sub_district_name=rec.sub_district_name,
            sub_district_code=rec.sub_district_code,
            locality_name=rec.locality_name,
            census_code=rec.census_code,
            ulb_code=rec.ulb_code,
            development_authority_name=rec.development_authority_name,
            geographic_classification=rec.classification.value,
            pmay_coverage_category=rec.pmay_coverage_category,
            record_validation_status=rec.verification_status.value,
            unresolved_reason=rec.unresolved_reason,
            raw_source_attributes=rec.raw_source_values,
            normalized_matching_fields={
                "state_code": rec.state_code,
                "district_code": rec.district_code,
                "census_code": rec.census_code,
                "locality_name_norm": _normalize_name(rec.locality_name),
            },
        )
        for rec in records
    ]
    try:
        repo.create_version_with_records(dv_orm, rec_orms)
    except IntegrityError:
        session.rollback()
        concurrent = repo.get_version_by_digest(metadata.source_id, metadata.source_digest)
        if concurrent is not None:
            c_meta = _version_orm_to_metadata(concurrent)
            c_recs = [_orm_to_normalized(r, c_meta) for r in concurrent.records]
            c_sum = IngestionSummary.model_validate(concurrent.import_summary).model_copy(
                update={"skipped_as_idempotent": True}
            )
            return c_recs, c_sum
        raise
    return records, summary


def ingest_pmay_xlsx_to_db(
    session: Session,
    path: pathlib.Path,
    *,
    dataset_kind: PmayDatasetKind,
    source_id: str,
    source_url: str,
    retrieved_at: Any,
    source_title: str = "PMAY Geographic Dataset",
    published_at: Any = None,
    verification_status: GeographicVerificationStatus = GeographicVerificationStatus.UNVERIFIED,
    last_checked_at: Any = None,
    sheet_name: str | None = None,
    imported_at: datetime | None = None,
) -> tuple[list[NormalizedGeographicRecord], IngestionSummary]:
    """Ingest an official PMAY Excel file into the database with SHA-256 versioning."""
    digest = sha256(path.read_bytes()).hexdigest()
    metadata = GeographicSourceMetadata(
        source_id=source_id,
        source_title=source_title,
        source_url=source_url,
        retrieved_at=retrieved_at,
        published_at=published_at,
        data_version=1,
        source_digest=digest,
        verification_status=verification_status,
        last_checked_at=last_checked_at,
    )
    rows = read_xlsx_rows(path, sheet_name=sheet_name)
    return ingest_pmay_rows_to_db(
        session,
        rows,
        dataset_kind=dataset_kind,
        metadata=metadata,
        imported_at=imported_at,
    )


def ingest_lgd_ulb_rows_to_db(
    session: Session,
    rows: Iterable[dict[str, Any]],
    *,
    metadata: GeographicSourceMetadata,
    imported_at: datetime | None = None,
) -> tuple[list[NormalizedGeographicRecord], IngestionSummary]:
    """Persist supporting LGD ULB identity records atomically."""
    store = GeographicDatasetStore()
    lgd_records = ingest_lgd_ulb_rows(rows, metadata=metadata, store=store)
    if not lgd_records:
        raise ValueError(f"Empty or invalid LGD input for source {metadata.source_id}")
    repo = GeographicRepository(session)
    existing = repo.get_version_by_digest(metadata.source_id, metadata.source_digest)
    if existing is not None:
        existing_meta = _version_orm_to_metadata(existing)
        return [_orm_to_normalized(r, existing_meta) for r in existing.records], IngestionSummary.model_validate(existing.import_summary).model_copy(update={"skipped_as_idempotent": True})
    next_ver = repo.next_version_number(metadata.source_id)
    effective_meta = metadata.model_copy(update={"data_version": next_ver})
    now = imported_at or datetime.now(timezone.utc)
    dv_id = f"{effective_meta.source_id}:v{effective_meta.data_version}"
    summary = IngestionSummary(
        source_id=effective_meta.source_id,
        data_version=effective_meta.data_version,
        source_digest=effective_meta.source_digest,
        total_rows_read=len(lgd_records),
        normalized_records=len(lgd_records),
        unresolved_records=0,
        duplicate_records=0,
        conflicting_records=0,
        skipped_as_idempotent=False,
        validation_errors=[],
    )
    dv_orm = DatasetVersionORM(
        dataset_version_id=dv_id,
        source_id=effective_meta.source_id,
        source_url=effective_meta.source_url,
        source_title=effective_meta.source_title,
        source_sha256=effective_meta.source_digest,
        retrieved_at=effective_meta.retrieved_at,
        published_at=effective_meta.published_at,
        imported_at=now,
        last_checked_at=effective_meta.last_checked_at,
        imported_record_count=len(lgd_records),
        rejected_record_count=0,
        dataset_classification=GeographicClassification.LGD_ULB_IDENTITY.value,
        extraction_status="extracted",
        validation_status="valid",
        source_verification_status=effective_meta.verification_status.value,
        dataset_schema_version="1.0",
        data_version=effective_meta.data_version,
        coverage_complete=effective_meta.coverage_complete,
        includes_subsequent_notifications=effective_meta.includes_subsequent_notifications,
        import_summary=summary.model_dump(mode="json"),
    )
    rec_orms = [
        GeographicRecordORM(
            dataset_version_id=dv_id,
            record_key=rec.record_key,
            state_name=rec.state_name,
            state_code=rec.state_code,
            district_name=rec.district_name,
            district_code=rec.district_code,
            sub_district_name=rec.sub_district_name,
            sub_district_code=rec.sub_district_code,
            locality_name=rec.locality_name,
            census_code=rec.census_code,
            ulb_code=rec.ulb_code,
            development_authority_name=rec.development_authority_name,
            geographic_classification=rec.classification.value,
            pmay_coverage_category=rec.pmay_coverage_category,
            record_validation_status=rec.verification_status.value,
            unresolved_reason=rec.unresolved_reason,
            raw_source_attributes=rec.raw_source_values,
            normalized_matching_fields={"ulb_code": rec.ulb_code, "state_code": rec.state_code},
        )
        for rec in lgd_records
    ]
    repo.create_version_with_records(dv_orm, rec_orms)
    return lgd_records, summary
