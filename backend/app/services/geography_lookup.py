"""Deterministic, fail-closed geographic lookup service for PMAY-U 2.0."""

from __future__ import annotations

from datetime import datetime, timedelta
import re

from sqlalchemy.orm import Session

from app.db.geography_repository import GeographicRepository
from app.schemas.geography import (
    AddressProvenance,
    GeographicClassification,
    GeographicLookupRequest,
    GeographicLookupResult,
    GeographicVerificationStatus,
    IngestionSummary,
    LookupOutcome,
    NormalizedGeographicRecord,
)
from app.services.geography_ingestion import (
    DatasetVersionEntry,
    GeographicDatasetStore,
    _orm_to_normalized,
    _version_orm_to_metadata,
)


def _is_aware(value: datetime | None) -> bool:
    return (
        isinstance(value, datetime)
        and value.tzinfo is not None
        and value.utcoffset() is not None
    )


def _norm(value: str | None) -> str:
    if not value:
        return ""
    return re.sub(r"\s+", " ", value.strip().lower())


def _unknown_result(
    request: GeographicLookupRequest,
    reasons: list[str],
    *,
    matched: list[NormalizedGeographicRecord] | None = None,
    lgd_refs: list[NormalizedGeographicRecord] | None = None,
    store: GeographicDatasetStore | None = None,
) -> GeographicLookupResult:
    entries = store.latest_pmay_entries() if store is not None else []
    return GeographicLookupResult(
        outcome=LookupOutcome.UNKNOWN,
        matched_records=matched or [],
        lgd_cross_references=lgd_refs or [],
        administrative_hierarchy={},
        coverage_classifications=[],
        source_versions={e.metadata.source_id: e.metadata.data_version for e in entries},
        source_digests={e.metadata.source_id: e.metadata.source_digest for e in entries},
        source_verification_statuses={e.metadata.source_id: e.metadata.verification_status for e in entries},
        source_last_checked={
            e.metadata.source_id: e.metadata.last_checked_at.isoformat() if e.metadata.last_checked_at else None
            for e in entries
        },
        provenance_used=request.provenance,
        unresolved_reasons=reasons,
        authoritative_eligibility_decision=False,
    )


def lookup_pmay_geography(
    request: GeographicLookupRequest,
    store: GeographicDatasetStore,
    *,
    evaluated_at: datetime,
    max_source_age: timedelta,
    dataset_complete: bool = True,
) -> GeographicLookupResult:
    """Resolve an applicant location against ingested PMAY geographic datasets.

    Never converts PIN-code-only input or failed name lookups on incomplete
    datasets into NOT_MATCHED, and never sets authoritative_eligibility_decision=True.
    """
    if not _is_aware(evaluated_at) or not isinstance(max_source_age, timedelta) or max_source_age <= timedelta(0):
        return _unknown_result(request, ["invalid_evaluation_policy_or_timestamp"], store=store)

    entries = store.latest_pmay_entries()
    if not entries:
        return _unknown_result(request, ["missing_geographic_dataset"], store=store)

    if not dataset_complete:
        return _unknown_result(request, ["incomplete_geographic_dataset"], store=store)

    # Check source verification/staleness across all active datasets.
    for entry in entries:
        meta = entry.metadata
        if meta.verification_status in (
            GeographicVerificationStatus.CONFLICTING,
            GeographicVerificationStatus.STALE,
            GeographicVerificationStatus.UNRESOLVED,
        ):
            return _unknown_result(request, [f"dataset_{meta.verification_status.value}:{meta.source_id}"], store=store)
        if meta.last_checked_at is None or not _is_aware(meta.last_checked_at):
            return _unknown_result(request, [f"missing_source_last_checked:{meta.source_id}"], store=store)
        if meta.last_checked_at > evaluated_at:
            return _unknown_result(request, [f"future_source_last_checked:{meta.source_id}"], store=store)
        if evaluated_at - meta.last_checked_at > max_source_age:
            return _unknown_result(request, [f"stale_source_dataset:{meta.source_id}"], store=store)

    # PIN-code-only or self-declared-without-admin-ids must never resolve coverage.
    has_census = bool(_norm(request.census_code))
    has_state = bool(_norm(request.state_code) or _norm(request.state_name))
    has_district = bool(_norm(request.district_code) or _norm(request.district_name))
    has_locality = bool(_norm(request.locality_name))

    if request.pin_code and not (has_census or (has_state and has_district and has_locality)):
        return _unknown_result(request, ["pin_code_only_insufficient"], store=store)

    if not has_census and not (has_state and has_district and has_locality):
        return _unknown_result(request, ["insufficient_administrative_identifiers"], store=store)

    if has_census and not re.fullmatch(r"\d{6}", (request.census_code or "").strip()):
        return _unknown_result(request, ["invalid_census_code_format"], store=store)

    all_records = store.all_pmay_records()
    lgd_refs: list[NormalizedGeographicRecord] = []
    if request.ulb_code:
        for recs in store.lgd_records.values():
            lgd_refs.extend(r for r in recs if r.ulb_code == request.ulb_code)

    candidates: list[NormalizedGeographicRecord] = []
    if has_census:
        target_code = _norm(request.census_code)
        candidates = [r for r in all_records if _norm(r.census_code) == target_code]
        if request.state_code:
            candidates = [r for r in candidates if not r.state_code or _norm(r.state_code) == _norm(request.state_code)]
        if request.district_code:
            candidates = [r for r in candidates if not r.district_code or _norm(r.district_code) == _norm(request.district_code)]
    else:
        for r in all_records:
            state_ok = (
                (_norm(request.state_code) and _norm(r.state_code) == _norm(request.state_code))
                or (_norm(request.state_name) and _norm(r.state_name) == _norm(request.state_name))
            )
            dist_ok = (
                (_norm(request.district_code) and _norm(r.district_code) == _norm(request.district_code))
                or (_norm(request.district_name) and _norm(r.district_name) == _norm(request.district_name))
            )
            loc_ok = _norm(r.locality_name) == _norm(request.locality_name)
            if state_ok and dist_ok and loc_ok:
                candidates.append(r)

    if not candidates:
        # Strict preconditions for NOT_MATCHED:
        # 1. Explicit administrative codes must be supplied.
        if not (has_census or (_norm(request.state_code) and _norm(request.district_code) and has_locality)):
            return _unknown_result(request, ["ambiguous_name_only_no_match"], lgd_refs=lgd_refs, store=store)
        # 2. Both statutory_town and planning_or_development_area categories must be present.
        present_categories = {
            r.pmay_coverage_category
            for entry in entries
            for r in entry.records
            if r.pmay_coverage_category
        }
        if not {"statutory_town", "planning_or_development_area"}.issubset(present_categories):
            return _unknown_result(
                request,
                ["missing_pmay_coverage_category"],
                lgd_refs=lgd_refs,
                store=store,
            )
        # 3. All active datasets must be VERIFIED, coverage_complete, and include subsequent notifications.
        eval_date = evaluated_at.date()
        for entry in entries:
            meta = entry.metadata
            if meta.verification_status is not GeographicVerificationStatus.VERIFIED:
                return _unknown_result(
                    request,
                    [f"unverified_source_cannot_establish_non_coverage:{meta.source_id}"],
                    lgd_refs=lgd_refs,
                    store=store,
                )
            if not meta.coverage_complete or not meta.includes_subsequent_notifications:
                return _unknown_result(
                    request,
                    [f"coverage_incomplete_for_negative_match:{meta.source_id}"],
                    lgd_refs=lgd_refs,
                    store=store,
                )
            if meta.effective_from is not None and eval_date < meta.effective_from:
                return _unknown_result(
                    request,
                    [f"source_not_yet_effective:{meta.source_id}"],
                    lgd_refs=lgd_refs,
                    store=store,
                )
            if meta.effective_until is not None and eval_date > meta.effective_until:
                return _unknown_result(
                    request,
                    [f"source_expired:{meta.source_id}"],
                    lgd_refs=lgd_refs,
                    store=store,
                )
        return GeographicLookupResult(
            outcome=LookupOutcome.NOT_MATCHED,
            matched_records=[],
            lgd_cross_references=lgd_refs,
            administrative_hierarchy={
                "state_code": request.state_code,
                "district_code": request.district_code,
                "census_code": request.census_code,
                "locality_name": request.locality_name,
            },
            coverage_classifications=[],
            source_versions={e.metadata.source_id: e.metadata.data_version for e in entries},
            source_digests={e.metadata.source_id: e.metadata.source_digest for e in entries},
            source_verification_statuses={e.metadata.source_id: e.metadata.verification_status for e in entries},
            source_last_checked={
                e.metadata.source_id: e.metadata.last_checked_at.isoformat() if e.metadata.last_checked_at else None
                for e in entries
            },
            provenance_used=request.provenance,
            unresolved_reasons=[],
            authoritative_eligibility_decision=False,
        )

    # Reject unresolved or conflicting candidate records.
    if any(
        r.verification_status in (GeographicVerificationStatus.UNRESOLVED, GeographicVerificationStatus.CONFLICTING)
        or r.classification is GeographicClassification.UNRESOLVED_LOCATION
        for r in candidates
    ):
        return _unknown_result(request, ["unresolved_or_conflicting_source_record"], matched=candidates, lgd_refs=lgd_refs, store=store)

    # Check if multiple distinct locations matched ambiguously.
    distinct_locations = {(r.state_code, r.district_code, r.census_code, _norm(r.locality_name)) for r in candidates}
    if len(distinct_locations) > 1:
        return _unknown_result(request, ["ambiguous_multiple_locations"], matched=candidates, lgd_refs=lgd_refs, store=store)

    primary = candidates[0]
    classifications = sorted({r.classification.value for r in candidates})
    return GeographicLookupResult(
        outcome=LookupOutcome.MATCHED,
        matched_records=candidates,
        lgd_cross_references=lgd_refs,
        administrative_hierarchy={
            "state_name": primary.state_name,
            "state_code": primary.state_code,
            "district_name": primary.district_name,
            "district_code": primary.district_code,
            "sub_district_name": primary.sub_district_name,
            "sub_district_code": primary.sub_district_code,
            "locality_name": primary.locality_name,
            "census_code": primary.census_code,
            "ulb_code": primary.ulb_code,
        },
        coverage_classifications=[GeographicClassification(c) for c in classifications],
        source_versions={e.metadata.source_id: e.metadata.data_version for e in entries},
        source_digests={e.metadata.source_id: e.metadata.source_digest for e in entries},
        source_verification_statuses={e.metadata.source_id: e.metadata.verification_status for e in entries},
        source_last_checked={
            e.metadata.source_id: e.metadata.last_checked_at.isoformat() if e.metadata.last_checked_at else None
            for e in entries
        },
        provenance_used=request.provenance,
        unresolved_reasons=[],
        authoritative_eligibility_decision=False,
    )


def lookup_pmay_geography_from_db(
    request: GeographicLookupRequest,
    session: Session,
    *,
    evaluated_at: datetime,
    max_source_age: timedelta,
    dataset_complete: bool = True,
    target_versions: dict[str, int] | None = None,
) -> GeographicLookupResult:
    """Resolve an applicant location against persisted dataset versions in SQLAlchemy."""
    repo = GeographicRepository(session)
    if target_versions:
        versions = []
        for source_id, ver_num in target_versions.items():
            ver = repo.get_version(source_id, ver_num)
            if ver is None:
                return _unknown_result(request, [f"missing_target_version:{source_id}:v{ver_num}"])
            versions.append(ver)
    else:
        versions = repo.list_latest_versions()

    store = GeographicDatasetStore()
    for ver in versions:
        meta = _version_orm_to_metadata(ver)
        recs = [_orm_to_normalized(r, meta) for r in ver.records]
        if ver.dataset_classification == GeographicClassification.LGD_ULB_IDENTITY.value:
            store.lgd_records[ver.source_id] = recs
        else:
            summary = IngestionSummary.model_validate(ver.import_summary)
            store.versions_by_source_id[ver.source_id] = [
                DatasetVersionEntry(metadata=meta, records=tuple(recs), summary=summary)
            ]

    return lookup_pmay_geography(
        request,
        store,
        evaluated_at=evaluated_at,
        max_source_age=max_source_age,
        dataset_complete=dataset_complete,
    )
