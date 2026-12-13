"""Unit and integration tests for the PMAY-U 2.0 geographic ingestion and lookup pipeline."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from hashlib import sha256
import pathlib
import zipfile

from app.schemas.geography import (
    AddressProvenance,
    GeographicClassification,
    GeographicLookupRequest,
    GeographicSourceMetadata,
    GeographicVerificationStatus,
    LookupOutcome,
)
from app.services.geography_ingestion import (
    GeographicDatasetStore,
    PmayDatasetKind,
    ingest_lgd_ulb_rows,
    ingest_pmay_rows,
    ingest_pmay_xlsx,
)
from app.services.geography_lookup import lookup_pmay_geography


EVALUATED_AT = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)
MAX_AGE = timedelta(days=30)


def _make_metadata(
    source_id: str = "SRC-PMAY-TEST",
    *,
    version: int = 1,
    digest: str | None = None,
    status: GeographicVerificationStatus = GeographicVerificationStatus.UNVERIFIED,
    last_checked_at: datetime | None = EVALUATED_AT,
) -> GeographicSourceMetadata:
    return GeographicSourceMetadata(
        source_id=source_id,
        source_url="https://pmay-urban.gov.in/index.php/planning_and_development_area",
        retrieved_at=EVALUATED_AT,
        data_version=version,
        source_digest=digest or sha256(f"{source_id}:{version}".encode()).hexdigest(),
        verification_status=status,
        last_checked_at=last_checked_at,
    )


def _write_minimal_xlsx(path: pathlib.Path, headers: list[str], rows: list[list[str]]) -> None:
    def _cell(val: str) -> str:
        escaped = val.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        return f'<c t="inlineStr"><is><t>{escaped}</t></is></c>'

    # Use sharedStrings for compatibility with read_xlsx_rows.
    strings: list[str] = []
    idx_map: dict[str, int] = {}

    def _s_idx(val: str) -> int:
        if val not in idx_map:
            idx_map[val] = len(strings)
            strings.append(val)
        return idx_map[val]

    all_rows = [headers] + rows
    row_xml_parts = []
    for r_i, row in enumerate(all_rows, start=1):
        cells = "".join(f'<c t="s"><v>{_s_idx(c)}</v></c>' for c in row)
        row_xml_parts.append(f'<row r="{r_i}">{cells}</row>')

    ss_items = "".join(f"<si><t>{s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')}</t></si>" for s in strings)
    shared_xml = f'<?xml version="1.0" encoding="UTF-8"?><sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">{ss_items}</sst>'
    wb_xml = '<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheets><sheet name="Sheet1" sheetId="1" r:id="rId1" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"/></sheets></workbook>'
    sheet_xml = f'<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>{"".join(row_xml_parts)}</sheetData></worksheet>'

    with zipfile.ZipFile(path, "w") as z:
        z.writestr("xl/sharedStrings.xml", shared_xml)
        z.writestr("xl/workbook.xml", wb_xml)
        z.writestr("xl/worksheets/sheet1.xml", sheet_xml)


def test_valid_statutory_town_planning_and_dev_authority_matches() -> None:
    store = GeographicDatasetStore()
    ingest_pmay_rows(
        [{"State": "A & N Islands", "State Code": "35", "District Code": "640", "District Name": "South Andaman", "Town Code": "804041", "Town  Name": "Port Blair"}],
        dataset_kind=PmayDatasetKind.STATUTORY_TOWNS,
        metadata=_make_metadata("SRC-STAT"),
        store=store,
    )
    ingest_pmay_rows(
        [
            {"State Name": "Andhra Pradesh", "State Code": "28", "District Name": "Anantapur", "District Code": "553", "Sub District Name": "Atmakur", "Sub District Code": "5322", "Village/Town Name": "Atmakur", "Village/Town Code": "594960", "Name of Development Authorities": "Anantapur Urban Development Authority"},
            {"State Name": "Uttar Pradesh", "State Code": "09", "District Name": "Gautam Buddha Nagar", "District Code": "141", "Sub District Name": "Dadri", "Sub District Code": "00740", "Village/Town Name": "Noida", "Village/Town Code": "800768", "Name of Development Authorities": "New Okhla Industrial Development Authority"},
        ],
        dataset_kind=PmayDatasetKind.PLANNING_AREAS,
        metadata=_make_metadata("SRC-PLAN"),
        store=store,
    )

    res_stat = lookup_pmay_geography(
        GeographicLookupRequest(census_code="804041", state_code="35", district_code="640"),
        store,
        evaluated_at=EVALUATED_AT,
        max_source_age=MAX_AGE,
    )
    assert res_stat.outcome is LookupOutcome.MATCHED
    assert GeographicClassification.CENSUS_2011_STATUTORY_TOWN in res_stat.coverage_classifications
    assert res_stat.authoritative_eligibility_decision is False

    res_uda = lookup_pmay_geography(
        GeographicLookupRequest(census_code="594960"),
        store,
        evaluated_at=EVALUATED_AT,
        max_source_age=MAX_AGE,
    )
    assert res_uda.outcome is LookupOutcome.MATCHED
    assert GeographicClassification.URBAN_DEVELOPMENT_AUTHORITY in res_uda.coverage_classifications

    res_ida = lookup_pmay_geography(
        GeographicLookupRequest(census_code="800768"),
        store,
        evaluated_at=EVALUATED_AT,
        max_source_age=MAX_AGE,
    )
    assert res_ida.outcome is LookupOutcome.MATCHED
    assert GeographicClassification.INDUSTRIAL_DEVELOPMENT_AUTHORITY in res_ida.coverage_classifications


def test_subsequent_notification_handling() -> None:
    store = GeographicDatasetStore()
    ingest_pmay_rows(
        [{"State": "Karnataka", "State Code": "29", "District Code": "572", "District Name": "Bengaluru Urban", "Town Code": "900001", "Town  Name": "New Notified Town"}],
        dataset_kind=PmayDatasetKind.SUBSEQUENT_NOTIFICATIONS,
        metadata=_make_metadata("SRC-SUBSEQ"),
        store=store,
    )
    res = lookup_pmay_geography(
        GeographicLookupRequest(census_code="900001"),
        store,
        evaluated_at=EVALUATED_AT,
        max_source_age=MAX_AGE,
    )
    assert res.outcome is LookupOutcome.MATCHED
    assert GeographicClassification.SUBSEQUENTLY_NOTIFIED_TOWN in res.coverage_classifications


def test_duplicate_conflicting_and_missing_identifiers_during_ingestion() -> None:
    store = GeographicDatasetStore()
    records, summary = ingest_pmay_rows(
        [
            {"State": "StateA", "State Code": "10", "District Code": "100", "District Name": "DistA", "Town Code": "800001", "Town  Name": "TownOne"},
            {"State": "StateA", "State Code": "10", "District Code": "100", "District Name": "DistA", "Town Code": "800001", "Town  Name": "TownOne"},
            {"State": "StateA", "State Code": "10", "District Code": "100", "District Name": "DistA", "Town Code": "", "Town  Name": "MissingCodeTown"},
            {"State": "", "State Code": "10", "District Code": "100", "District Name": "DistA", "Town Code": "800002", "Town  Name": "NoState"},
        ],
        dataset_kind=PmayDatasetKind.STATUTORY_TOWNS,
        metadata=_make_metadata("SRC-DUP"),
        store=store,
    )
    assert summary.total_rows_read == 4
    assert summary.duplicate_records == 1
    assert summary.unresolved_records == 1
    assert len(summary.validation_errors) == 1
    assert any(r.classification is GeographicClassification.UNRESOLVED_LOCATION for r in records)

    res_missing_code = lookup_pmay_geography(
        GeographicLookupRequest(state_code="10", district_code="100", locality_name="MissingCodeTown"),
        store,
        evaluated_at=EVALUATED_AT,
        max_source_age=MAX_AGE,
    )
    assert res_missing_code.outcome is LookupOutcome.UNKNOWN
    assert "unresolved_or_conflicting_source_record" in res_missing_code.unresolved_reasons


def test_ambiguous_town_names_and_unknown_locality() -> None:
    store = GeographicDatasetStore()
    ingest_pmay_rows(
        [
            {"State": "StateA", "State Code": "10", "District Code": "101", "District Name": "North", "Town Code": "800010", "Town  Name": "Rampur"},
            {"State": "StateA", "State Code": "10", "District Code": "102", "District Name": "South", "Town Code": "800011", "Town  Name": "Rampur"},
        ],
        dataset_kind=PmayDatasetKind.STATUTORY_TOWNS,
        metadata=_make_metadata("SRC-AMB"),
        store=store,
    )
    # Name-only without district_code cannot return NOT_MATCHED or ambiguous MATCHED.
    res_name_only = lookup_pmay_geography(
        GeographicLookupRequest(state_name="StateA", district_name="UnknownDist", locality_name="Rampur"),
        store,
        evaluated_at=EVALUATED_AT,
        max_source_age=MAX_AGE,
    )
    assert res_name_only.outcome is LookupOutcome.UNKNOWN

    # Unknown locality on unverified dataset must fail closed to UNKNOWN, never NOT_MATCHED.
    res_unverified = lookup_pmay_geography(
        GeographicLookupRequest(state_code="10", district_code="101", census_code="999999", locality_name="NonExistent"),
        store,
        evaluated_at=EVALUATED_AT,
        max_source_age=MAX_AGE,
        dataset_complete=True,
    )
    assert res_unverified.outcome is LookupOutcome.UNKNOWN
    assert "missing_pmay_coverage_category" in res_unverified.unresolved_reasons

    # Invalid census_code format returns UNKNOWN.
    res_bad_code = lookup_pmay_geography(
        GeographicLookupRequest(state_code="10", district_code="101", census_code="999", locality_name="NonExistent"),
        store,
        evaluated_at=EVALUATED_AT,
        max_source_age=MAX_AGE,
    )
    assert res_bad_code.outcome is LookupOutcome.UNKNOWN
    assert "invalid_census_code_format" in res_bad_code.unresolved_reasons

    # Verified but missing coverage_complete / includes_subsequent_notifications returns UNKNOWN.
    partial_store = GeographicDatasetStore()
    ingest_pmay_rows(
        [{"State": "StateA", "State Code": "10", "District Code": "101", "District Name": "North", "Town Code": "800010", "Town  Name": "Rampur"}],
        dataset_kind=PmayDatasetKind.STATUTORY_TOWNS,
        metadata=_make_metadata("SRC-PARTIAL", status=GeographicVerificationStatus.VERIFIED),
        store=partial_store,
    )
    ingest_pmay_rows(
        [{"State Name": "StateA", "State Code": "10", "District Name": "North", "District Code": "101", "Sub District Name": "SubA", "Sub District Code": "1001", "Village/Town Name": "PlanVill", "Village/Town Code": "500001", "Name of Development Authorities": "StateA Urban Development Authority"}],
        dataset_kind=PmayDatasetKind.PLANNING_AREAS,
        metadata=_make_metadata("SRC-PARTIAL-PLAN", status=GeographicVerificationStatus.VERIFIED),
        store=partial_store,
    )
    res_partial = lookup_pmay_geography(
        GeographicLookupRequest(state_code="10", district_code="101", census_code="999999", locality_name="NonExistent"),
        partial_store,
        evaluated_at=EVALUATED_AT,
        max_source_age=MAX_AGE,
        dataset_complete=True,
    )
    assert res_partial.outcome is LookupOutcome.UNKNOWN
    assert "coverage_incomplete_for_negative_match:SRC-PARTIAL" in res_partial.unresolved_reasons

    # Verified + coverage_complete + includes_subsequent_notifications on statutory_towns ONLY
    # still returns UNKNOWN because planning_or_development_area category is missing.
    complete_store = GeographicDatasetStore()
    ingest_pmay_rows(
        [{"State": "StateA", "State Code": "10", "District Code": "101", "District Name": "North", "Town Code": "800010", "Town  Name": "Rampur"}],
        dataset_kind=PmayDatasetKind.STATUTORY_TOWNS,
        metadata=_make_metadata("SRC-COMP", status=GeographicVerificationStatus.VERIFIED).model_copy(
            update={"coverage_complete": True, "includes_subsequent_notifications": True}
        ),
        store=complete_store,
    )
    res_missing_cat = lookup_pmay_geography(
        GeographicLookupRequest(state_code="10", district_code="101", census_code="999999", locality_name="NonExistent"),
        complete_store,
        evaluated_at=EVALUATED_AT,
        max_source_age=MAX_AGE,
        dataset_complete=True,
    )
    assert res_missing_cat.outcome is LookupOutcome.UNKNOWN
    assert "missing_pmay_coverage_category" in res_missing_cat.unresolved_reasons

    # Adding verified + complete PLANNING_AREAS enables safe NOT_MATCHED.
    ingest_pmay_rows(
        [{"State Name": "StateA", "State Code": "10", "District Name": "North", "District Code": "101", "Sub District Name": "SubA", "Sub District Code": "1001", "Village/Town Name": "PlanVill", "Village/Town Code": "500001", "Name of Development Authorities": "StateA Urban Development Authority"}],
        dataset_kind=PmayDatasetKind.PLANNING_AREAS,
        metadata=_make_metadata("SRC-COMP-PLAN", status=GeographicVerificationStatus.VERIFIED).model_copy(
            update={"coverage_complete": True, "includes_subsequent_notifications": True}
        ),
        store=complete_store,
    )
    res_not_matched = lookup_pmay_geography(
        GeographicLookupRequest(state_code="10", district_code="101", census_code="999999", locality_name="NonExistent"),
        complete_store,
        evaluated_at=EVALUATED_AT,
        max_source_age=MAX_AGE,
        dataset_complete=True,
    )
    assert res_not_matched.outcome is LookupOutcome.NOT_MATCHED
    assert res_not_matched.authoritative_eligibility_decision is False

    # Same unknown locality on incomplete dataset must fail closed to UNKNOWN, never NOT_MATCHED.
    res_incomplete = lookup_pmay_geography(
        GeographicLookupRequest(state_code="10", district_code="101", census_code="999999", locality_name="NonExistent"),
        store,
        evaluated_at=EVALUATED_AT,
        max_source_age=MAX_AGE,
        dataset_complete=False,
    )
    assert res_incomplete.outcome is LookupOutcome.UNKNOWN
    assert "incomplete_geographic_dataset" in res_incomplete.unresolved_reasons


def test_stale_missing_invalid_dataset_and_pin_code_only() -> None:
    empty_store = GeographicDatasetStore()
    assert lookup_pmay_geography(
        GeographicLookupRequest(census_code="804041"),
        empty_store,
        evaluated_at=EVALUATED_AT,
        max_source_age=MAX_AGE,
    ).outcome is LookupOutcome.UNKNOWN

    stale_store = GeographicDatasetStore()
    ingest_pmay_rows(
        [{"State": "A & N Islands", "State Code": "35", "District Code": "640", "District Name": "South Andaman", "Town Code": "804041", "Town  Name": "Port Blair"}],
        dataset_kind=PmayDatasetKind.STATUTORY_TOWNS,
        metadata=_make_metadata("SRC-STALE", last_checked_at=EVALUATED_AT - timedelta(days=45)),
        store=stale_store,
    )
    res_stale = lookup_pmay_geography(
        GeographicLookupRequest(census_code="804041"),
        stale_store,
        evaluated_at=EVALUATED_AT,
        max_source_age=MAX_AGE,
    )
    assert res_stale.outcome is LookupOutcome.UNKNOWN
    assert any(r.startswith("stale_source_dataset:") for r in res_stale.unresolved_reasons)

    fresh_store = GeographicDatasetStore()
    ingest_pmay_rows(
        [{"State": "A & N Islands", "State Code": "35", "District Code": "640", "District Name": "South Andaman", "Town Code": "804041", "Town  Name": "Port Blair"}],
        dataset_kind=PmayDatasetKind.STATUTORY_TOWNS,
        metadata=_make_metadata("SRC-FRESH"),
        store=fresh_store,
    )
    res_pin = lookup_pmay_geography(
        GeographicLookupRequest(pin_code="744101", provenance=AddressProvenance.APPLICANT_PIN_CODE),
        fresh_store,
        evaluated_at=EVALUATED_AT,
        max_source_age=MAX_AGE,
    )
    assert res_pin.outcome is LookupOutcome.UNKNOWN
    assert "pin_code_only_insufficient" in res_pin.unresolved_reasons


def test_version_preservation_idempotent_xlsx_ingestion_and_lgd_support(tmp_path: pathlib.Path) -> None:
    xlsx_path = tmp_path / "stat.xlsx"
    _write_minimal_xlsx(
        xlsx_path,
        ["State", "State Code", "District Code", "District Name", "Town Code", "Town  Name"],
        [["A & N Islands", "35", "640", "South Andaman", "804041", "Port Blair"]],
    )
    store = GeographicDatasetStore()
    _, sum1 = ingest_pmay_xlsx(
        xlsx_path,
        dataset_kind=PmayDatasetKind.STATUTORY_TOWNS,
        source_id="SRC-XLSX",
        source_url="https://pmay-urban.gov.in/uploads/planning-developments/6304713ba163b-Statutory%20Town-01.08.2022.xlsx",
        retrieved_at=EVALUATED_AT,
        data_version=1,
        last_checked_at=EVALUATED_AT,
        store=store,
    )
    assert sum1.skipped_as_idempotent is False
    assert sum1.normalized_records == 1

    # Re-ingesting identical file is idempotent.
    _, sum2 = ingest_pmay_xlsx(
        xlsx_path,
        dataset_kind=PmayDatasetKind.STATUTORY_TOWNS,
        source_id="SRC-XLSX",
        source_url="https://pmay-urban.gov.in/uploads/planning-developments/6304713ba163b-Statutory%20Town-01.08.2022.xlsx",
        retrieved_at=EVALUATED_AT,
        data_version=1,
        last_checked_at=EVALUATED_AT,
        store=store,
    )
    assert sum2.skipped_as_idempotent is True
    assert len(store.versions_by_source_id["SRC-XLSX"]) == 1

    # Ingesting a new version preserves v1 history.
    _write_minimal_xlsx(
        xlsx_path,
        ["State", "State Code", "District Code", "District Name", "Town Code", "Town  Name"],
        [
            ["A & N Islands", "35", "640", "South Andaman", "804041", "Port Blair"],
            ["Karnataka", "29", "572", "Bengaluru Urban", "803162", "Bengaluru"],
        ],
    )
    ingest_pmay_xlsx(
        xlsx_path,
        dataset_kind=PmayDatasetKind.STATUTORY_TOWNS,
        source_id="SRC-XLSX",
        source_url="https://pmay-urban.gov.in/uploads/planning-developments/6304713ba163b-Statutory%20Town-01.08.2022.xlsx",
        retrieved_at=EVALUATED_AT,
        data_version=2,
        last_checked_at=EVALUATED_AT,
        store=store,
    )
    assert len(store.versions_by_source_id["SRC-XLSX"]) == 2

    # LGD ULB cross-reference enriches matched result without overriding PMAY coverage.
    ingest_lgd_ulb_rows(
        [{"State Name": "A & N Islands", "State Code": "35", "District Name": "South Andaman", "District Code": "640", "ULB Code": "250001", "ULB Name": "Port Blair Municipal Council"}],
        metadata=_make_metadata("SRC-LGD"),
        store=store,
    )
    res = lookup_pmay_geography(
        GeographicLookupRequest(census_code="804041", ulb_code="250001"),
        store,
        evaluated_at=EVALUATED_AT,
        max_source_age=MAX_AGE,
    )
    assert res.outcome is LookupOutcome.MATCHED
    assert len(res.lgd_cross_references) == 1
    assert res.source_versions["SRC-XLSX"] == 2
