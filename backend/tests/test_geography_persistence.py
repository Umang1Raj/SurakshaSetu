"""Database persistence, Alembic migration, and lookup traceability tests for PMAY geography."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from hashlib import sha256
import pathlib

from alembic import command
from alembic.config import Config
import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.geography_models import DatasetVersionORM, GeographicRecordORM
from app.db.geography_repository import GeographicRepository
from app.schemas.geography import (
    AddressProvenance,
    GeographicClassification,
    GeographicLookupRequest,
    GeographicSourceMetadata,
    GeographicVerificationStatus,
    LookupOutcome,
)
from app.services.geography_ingestion import (
    PmayDatasetKind,
    ingest_lgd_ulb_rows_to_db,
    ingest_pmay_rows_to_db,
    ingest_pmay_xlsx_to_db,
    read_xlsx_rows,
)
from app.services.geography_lookup import lookup_pmay_geography_from_db
from tests.test_geography_pipeline import _write_minimal_xlsx


BACKEND_DIR = pathlib.Path(__file__).resolve().parents[1]
EVALUATED_AT = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)
MAX_AGE = timedelta(days=30)


def _alembic_config(db_url: str) -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.attributes["database_url"] = db_url
    return cfg


def _make_metadata(
    source_id: str = "SRC-DB-TEST",
    *,
    digest: str | None = None,
    last_checked_at: datetime | None = EVALUATED_AT,
) -> GeographicSourceMetadata:
    return GeographicSourceMetadata(
        source_id=source_id,
        source_title="PMAY Test Dataset",
        source_url="https://pmay-urban.gov.in/index.php/planning_and_development_area",
        retrieved_at=EVALUATED_AT,
        data_version=1,
        source_digest=digest or sha256(source_id.encode()).hexdigest(),
        verification_status=GeographicVerificationStatus.UNVERIFIED,
        last_checked_at=last_checked_at,
    )


def test_alembic_migration_upgrade_downgrade_reupgrade(tmp_path: pathlib.Path) -> None:
    db_path = tmp_path / "geo_mig.db"
    db_url = f"sqlite:///{db_path}"
    cfg = _alembic_config(db_url)

    command.upgrade(cfg, "head")
    engine = create_engine(db_url)
    tables = set(inspect(engine).get_table_names())
    assert "pmay_dataset_versions" in tables
    assert "pmay_geographic_records" in tables

    command.downgrade(cfg, "0002_nationwide_registry")
    tables_after_down = set(inspect(engine).get_table_names())
    assert "pmay_dataset_versions" not in tables_after_down
    assert "pmay_geographic_records" not in tables_after_down
    assert "schemes" in tables_after_down

    command.upgrade(cfg, "head")
    tables_re = set(inspect(engine).get_table_names())
    assert "pmay_dataset_versions" in tables_re
    assert "pmay_geographic_records" in tables_re


def test_db_versioning_idempotency_historical_lookup_and_rollback(tmp_path: pathlib.Path) -> None:
    db_path = tmp_path / "geo_store.db"
    db_url = f"sqlite:///{db_path}"
    command.upgrade(_alembic_config(db_url), "head")
    engine = create_engine(db_url)

    xlsx_path = tmp_path / "stat.xlsx"
    _write_minimal_xlsx(
        xlsx_path,
        ["State", "State Code", "District Code", "District Name", "Town Code", "Town  Name"],
        [["A & N Islands", "35", "640", "South Andaman", "804041", "Port Blair"]],
    )

    with Session(engine) as session:
        recs_v1, sum_v1 = ingest_pmay_xlsx_to_db(
            session,
            xlsx_path,
            dataset_kind=PmayDatasetKind.STATUTORY_TOWNS,
            source_id="SRC-STAT-DB",
            source_url="https://pmay-urban.gov.in/uploads/planning-developments/6304713ba163b-Statutory%20Town-01.08.2022.xlsx",
            retrieved_at=EVALUATED_AT,
            last_checked_at=EVALUATED_AT,
        )
        session.commit()
        assert len(recs_v1) == 1
        assert sum_v1.data_version == 1
        assert sum_v1.skipped_as_idempotent is False

        # Identical file re-import is idempotent.
        _, sum_idem = ingest_pmay_xlsx_to_db(
            session,
            xlsx_path,
            dataset_kind=PmayDatasetKind.STATUTORY_TOWNS,
            source_id="SRC-STAT-DB",
            source_url="https://pmay-urban.gov.in/uploads/planning-developments/6304713ba163b-Statutory%20Town-01.08.2022.xlsx",
            retrieved_at=EVALUATED_AT,
            last_checked_at=EVALUATED_AT,
        )
        assert sum_idem.skipped_as_idempotent is True

        # Changed file creates v2 while preserving v1.
        _write_minimal_xlsx(
            xlsx_path,
            ["State", "State Code", "District Code", "District Name", "Town Code", "Town  Name"],
            [
                ["A & N Islands", "35", "640", "South Andaman", "804041", "Port Blair"],
                ["Karnataka", "29", "572", "Bengaluru Urban", "803162", "Bengaluru"],
            ],
        )
        _, sum_v2 = ingest_pmay_xlsx_to_db(
            session,
            xlsx_path,
            dataset_kind=PmayDatasetKind.STATUTORY_TOWNS,
            source_id="SRC-STAT-DB",
            source_url="https://pmay-urban.gov.in/uploads/planning-developments/6304713ba163b-Statutory%20Town-01.08.2022.xlsx",
            retrieved_at=EVALUATED_AT,
            last_checked_at=EVALUATED_AT,
        )
        session.commit()
        assert sum_v2.data_version == 2
        assert sum_v2.normalized_records == 2

        repo = GeographicRepository(session)
        assert len(repo.list_versions("SRC-STAT-DB")) == 2

        # Historical v1 lookup on unverified dataset does not see v2-only record and fails closed to UNKNOWN.
        res_v1 = lookup_pmay_geography_from_db(
            GeographicLookupRequest(census_code="803162", state_code="29", district_code="572"),
            session,
            evaluated_at=EVALUATED_AT,
            max_source_age=MAX_AGE,
            target_versions={"SRC-STAT-DB": 1},
        )
        assert res_v1.outcome is LookupOutcome.UNKNOWN
        assert res_v1.unresolved_reasons
        assert res_v1.source_versions["SRC-STAT-DB"] == 1
        assert res_v1.source_verification_statuses["SRC-STAT-DB"] is GeographicVerificationStatus.UNVERIFIED
        assert res_v1.authoritative_eligibility_decision is False

        # Latest (v2) lookup matches Bengaluru and includes SHA-256 digest.
        res_v2 = lookup_pmay_geography_from_db(
            GeographicLookupRequest(census_code="803162"),
            session,
            evaluated_at=EVALUATED_AT,
            max_source_age=MAX_AGE,
        )
        assert res_v2.outcome is LookupOutcome.MATCHED
        assert res_v2.source_versions["SRC-STAT-DB"] == 2
        assert res_v2.source_digests["SRC-STAT-DB"] == sum_v2.source_digest

        # LGD ULB cross-reference from DB does not override PMAY coverage.
        ingest_lgd_ulb_rows_to_db(
            session,
            [{"State Name": "Karnataka", "State Code": "29", "District Name": "Bengaluru Urban", "District Code": "572", "ULB Code": "250099", "ULB Name": "BBMP"}],
            metadata=_make_metadata("SRC-LGD-DB"),
        )
        session.commit()

        res_lgd_only = lookup_pmay_geography_from_db(
            GeographicLookupRequest(ulb_code="250099", provenance=AddressProvenance.APPLICANT_SELF_DECLARED),
            session,
            evaluated_at=EVALUATED_AT,
            max_source_age=MAX_AGE,
        )
        assert res_lgd_only.outcome is LookupOutcome.UNKNOWN

        # Empty input fails and leaves no partial version.
        with pytest.raises(ValueError, match="Empty geographic input"):
            ingest_pmay_rows_to_db(
                session,
                [],
                dataset_kind=PmayDatasetKind.STATUTORY_TOWNS,
                metadata=_make_metadata("SRC-EMPTY"),
            )
        assert repo.get_latest_version("SRC-EMPTY") is None


def test_malformed_xlsx_and_unique_constraints(tmp_path: pathlib.Path) -> None:
    bad_xlsx = tmp_path / "bad.xlsx"
    bad_xlsx.write_bytes(b"not-a-zip-file")
    with pytest.raises(ValueError, match="Malformed XLSX workbook"):
        read_xlsx_rows(bad_xlsx)

    db_path = tmp_path / "geo_uc.db"
    db_url = f"sqlite:///{db_path}"
    command.upgrade(_alembic_config(db_url), "head")
    engine = create_engine(db_url)

    with Session(engine) as session:
        dv = DatasetVersionORM(
            dataset_version_id="SRC-UC:v1",
            source_id="SRC-UC",
            source_url="https://example.com",
            source_title="Test",
            source_sha256="a" * 64,
            retrieved_at=EVALUATED_AT,
            published_at=None,
            imported_at=EVALUATED_AT,
            last_checked_at=EVALUATED_AT,
            imported_record_count=0,
            rejected_record_count=0,
            dataset_classification="statutory_towns",
            extraction_status="extracted",
            validation_status="valid",
            source_verification_status="unverified",
            dataset_schema_version="1.0",
            data_version=1,
            import_summary={},
        )
        session.add(dv)
        session.commit()

        dup_dv = DatasetVersionORM(
            dataset_version_id="SRC-UC:v1-dup",
            source_id="SRC-UC",
            source_url="https://example.com",
            source_title="Test",
            source_sha256="a" * 64,
            retrieved_at=EVALUATED_AT,
            published_at=None,
            imported_at=EVALUATED_AT,
            last_checked_at=EVALUATED_AT,
            imported_record_count=0,
            rejected_record_count=0,
            dataset_classification="statutory_towns",
            extraction_status="extracted",
            validation_status="valid",
            source_verification_status="unverified",
            dataset_schema_version="1.0",
            data_version=2,
            import_summary={},
        )
        session.add(dup_dv)
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()


def test_coverage_flags_persist_across_db_reopen(tmp_path: pathlib.Path) -> None:
    db_path = tmp_path / "geo_flags.db"
    db_url = f"sqlite:///{db_path}"
    command.upgrade(_alembic_config(db_url), "head")
    engine = create_engine(db_url)

    meta_stat = _make_metadata("SRC-FLAG-STAT").model_copy(
        update={
            "verification_status": GeographicVerificationStatus.VERIFIED,
            "coverage_complete": True,
            "includes_subsequent_notifications": True,
        }
    )
    meta_plan = _make_metadata("SRC-FLAG-PLAN").model_copy(
        update={
            "verification_status": GeographicVerificationStatus.VERIFIED,
            "coverage_complete": True,
            "includes_subsequent_notifications": True,
        }
    )

    with Session(engine) as session:
        ingest_pmay_rows_to_db(
            session,
            [{"State": "StateA", "State Code": "10", "District Code": "101", "District Name": "North", "Town Code": "800010", "Town  Name": "Rampur"}],
            dataset_kind=PmayDatasetKind.STATUTORY_TOWNS,
            metadata=meta_stat,
        )
        ingest_pmay_rows_to_db(
            session,
            [{"State Name": "StateA", "State Code": "10", "District Name": "North", "District Code": "101", "Sub District Name": "SubA", "Sub District Code": "1001", "Village/Town Name": "PlanVill", "Village/Town Code": "500001", "Name of Development Authorities": "StateA Urban Development Authority"}],
            dataset_kind=PmayDatasetKind.PLANNING_AREAS,
            metadata=meta_plan,
        )
        session.commit()

    # Reopen in a fresh session and verify NOT_MATCHED succeeds (flags survived round-trip).
    with Session(engine) as session:
        res = lookup_pmay_geography_from_db(
            GeographicLookupRequest(state_code="10", district_code="101", census_code="999999", locality_name="NonExistent"),
            session,
            evaluated_at=EVALUATED_AT,
            max_source_age=MAX_AGE,
        )
        assert res.outcome is LookupOutcome.NOT_MATCHED
