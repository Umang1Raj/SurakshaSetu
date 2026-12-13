"""Read-only API integration for deterministic eligibility evaluation."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from threading import Lock
from typing import Any, Callable, Iterator
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.repositories import (
    MAX_PAGE_SIZE,
    EligibilityRuleRepository,
    SchemeRepository,
    SourceRepository,
)
from app.db.session import get_db_session
from app.schemas.eligibility import EligibilityEvaluationResponse
from app.schemas.applicant_facts import ApplicantFacts, EligibilityEvaluationRequest, from_client_request
from app.services.attestation_verifier import DatabaseAttestationVerifier
from app.schemas.knowledge_base import EligibilityRuleRecord, PolicyScope, SchemeRecord
from app.services.eligibility_gate import (
    EligibilityGatePolicy,
    MissingEffectiveDatePolicy,
    evaluate_eligibility_with_gates,
)

router = APIRouter(tags=["eligibility"])
_QUERY_ONLY_PREVIOUS_SETTING = "surakshasetu_query_only_previous_setting"
_POOL_LISTENER_LOCK = Lock()


@dataclass(slots=True)
class _ReadCleanupState:
    failed: bool = False


def _set_query_only_setting(dbapi_connection: Any, previous_setting: int) -> None:
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute(f"PRAGMA query_only={'ON' if previous_setting else 'OFF'}")
    finally:
        cursor.close()


def _close_uncertain_dbapi_connection(dbapi_connection: Any) -> None:
    dbapi_connection.close()


def _discard_uncertain_connection(dbapi_connection: Any, connection_record: Any) -> None:
    """Invalidate the connection, with a detach fallback if invalidation fails."""
    try:
        connection_record.invalidate()
    except Exception:
        # SQLAlchemy 2.0.59 marks a still-attached record for soft invalidation
        # in invalidate()'s finally block, but recycle timestamps can compare
        # equal. Detach it now so the next checkout must create a fresh DBAPI
        # connection even if invalidation callbacks or close raise.
        pass

    if connection_record.dbapi_connection is dbapi_connection:
        try:
            _close_uncertain_dbapi_connection(dbapi_connection)
        except Exception:
            # The handle may be uncloseable, but it must never remain attached
            # to a pool record that can be checked out again.
            pass
        finally:
            connection_record.dbapi_connection = None


def _restore_query_only_on_checkin(dbapi_connection: Any, connection_record: Any) -> None:
    """Restore a marked SQLite connection after transaction end, before pool reuse."""
    cleanup_marker = connection_record.info.get(_QUERY_ONLY_PREVIOUS_SETTING)
    if cleanup_marker is None:
        return

    previous_setting, cleanup_state = cleanup_marker
    try:
        if dbapi_connection is None:
            cleanup_state.failed = True
            return
        # SQLAlchemy checks the connection in only after commit/rollback. Be
        # defensive if a driver leaves a physical transaction active anyway.
        if dbapi_connection.in_transaction:
            dbapi_connection.rollback()
        _set_query_only_setting(dbapi_connection, previous_setting)
    except Exception:
        # Record request-visible failure before clearing the per-connection
        # marker. The callback must still return normally for SQLAlchemy's
        # checkin implementation to return this pool record.
        cleanup_state.failed = True
        # Never reuse the connection if restoring its safety setting fails.
        # Invalidation/detachment is handled without allowing this checkin
        # listener to abort SQLAlchemy's normal pool-record return path.
        _discard_uncertain_connection(dbapi_connection, connection_record)
    finally:
        connection_record.info.pop(_QUERY_ONLY_PREVIOUS_SETTING, None)


@contextmanager
def _read_snapshot(session: Session, cleanup_state: _ReadCleanupState) -> Iterator[None]:
    """Keep evaluation reads on one connection and one physical DB snapshot.

    SQLAlchemy's Session transaction alone may be only virtual for SQLite under
    legacy sqlite3 transaction control: SELECT does not necessarily emit BEGIN.
    Explicitly begin on the Session's connection before the first repository
    read, and enable SQLite query_only for the duration of the transaction.
    Other database dialects use their normal SQLAlchemy transaction behavior.
    """
    with session.begin():
        connection = session.connection()
        if connection.dialect.name != "sqlite":
            yield
            return

        dbapi_connection = connection.connection.driver_connection
        previous_query_only = connection.exec_driver_sql("PRAGMA query_only").scalar_one()
        pool = connection.engine.pool
        with _POOL_LISTENER_LOCK:
            if not event.contains(pool, "checkin", _restore_query_only_on_checkin):
                event.listen(pool, "checkin", _restore_query_only_on_checkin)
        connection.info[_QUERY_ONLY_PREVIOUS_SETTING] = (
            previous_query_only,
            cleanup_state,
        )
        connection.exec_driver_sql("PRAGMA query_only=ON")
        if not dbapi_connection.in_transaction:
            connection.exec_driver_sql("BEGIN")
        # The pool check-in listener restores query_only only after the
        # session transaction commits or rolls back, before this DBAPI
        # connection can be checked out again.
        yield


def _configured_policy(settings: Settings) -> tuple[EligibilityGatePolicy, ZoneInfo]:
    if (
        not settings.eligibility_api_enabled
        or settings.environment not in {"development", "test"}
        or settings.eligibility_max_source_age_days is None
        or settings.eligibility_missing_effective_date_policy is None
    ):
        raise HTTPException(status_code=503, detail="Eligibility evaluation is unavailable.")

    try:
        policy = EligibilityGatePolicy(
            max_source_age=timedelta(days=settings.eligibility_max_source_age_days),
            missing_effective_date_policy=MissingEffectiveDatePolicy(
                settings.eligibility_missing_effective_date_policy
            ),
            authorized_policy_reviewers=frozenset(settings.eligibility_policy_reviewers),
            require_server_attestation=(settings.environment == "production"),
        )
        evaluation_timezone = ZoneInfo(settings.eligibility_evaluation_timezone)
    except (TypeError, ValueError, ZoneInfoNotFoundError):
        raise HTTPException(status_code=503, detail="Eligibility evaluation is unavailable.") from None

    return policy, evaluation_timezone


def _load_scheme_rules(
    repository: EligibilityRuleRepository,
    scheme: SchemeRecord,
) -> list[EligibilityRuleRecord]:
    """Load every same-scheme rule and fetch any absent explicit references."""
    records_by_id: dict[str, EligibilityRuleRecord] = {}
    page = 1
    while True:
        batch = repository.list(
            scheme_id=scheme.scheme_id,
            page=page,
            page_size=MAX_PAGE_SIZE,
        )
        for record in batch:
            records_by_id[record.rule_id] = record
        if len(batch) < MAX_PAGE_SIZE:
            break
        page += 1

    for referenced_rule_id in sorted(set(scheme.eligibility_rule_ids)):
        if referenced_rule_id in records_by_id:
            continue
        referenced_rule = repository.get(referenced_rule_id)
        if referenced_rule is not None:
            records_by_id[referenced_rule.rule_id] = referenced_rule

    return [records_by_id[rule_id] for rule_id in sorted(records_by_id)]


@router.post(
    "/schemes/{scheme_id}/eligibility/evaluate",
    response_model=EligibilityEvaluationResponse,
    summary="Evaluate scheme eligibility",
)
def evaluate_scheme_eligibility(
    scheme_id: str,
    request: Request,
    payload: EligibilityEvaluationRequest,
    session: Session = Depends(get_db_session),
) -> EligibilityEvaluationResponse:
    """Evaluate an explicit vertical/facts request; submitted facts are self-declared.

    Applicant data is held only in request memory and is never persisted or
    included in the response.
    """
    settings: Settings = request.app.state.settings
    policy, evaluation_timezone = _configured_policy(settings)
    cleanup_state = _ReadCleanupState()
    response: EligibilityEvaluationResponse | None = None
    evaluation_error: BaseException | None = None
    try:
        with _read_snapshot(session, cleanup_state):
            scheme = SchemeRepository(session).get(scheme_id)
            if scheme is None:
                raise HTTPException(status_code=404, detail="Scheme not found.")

            rules = _load_scheme_rules(EligibilityRuleRepository(session), scheme)
            required_source_ids = set(scheme.source_ids)
            for criterion in scheme.policy_inventory.scheme_wide.criteria:
                required_source_ids.update(criterion.source_ids)
            vertical_inventory = scheme.policy_inventory.verticals.get(payload.vertical)
            if vertical_inventory is not None:
                for criterion in vertical_inventory.criteria:
                    required_source_ids.update(criterion.source_ids)
            # Load citations for selected rules and malformed cross-scheme
            # references so diagnostics do not mislabel an existing source as
            # missing. The gate ignores legitimate other-vertical sources.
            for rule in rules:
                required_source_ids.update(rule.source_ids)
            source_repository = SourceRepository(session)
            sources = [
                source
                for source_id in sorted(required_source_ids)
                if (source := source_repository.get(source_id)) is not None
            ]

            evaluated_at = datetime.now(timezone.utc)
            evaluation_date = evaluated_at.astimezone(evaluation_timezone).date()
            facts = from_client_request(payload)
            trusted_provider = getattr(request.app.state, "applicant_fact_provider", None)
            if trusted_provider is not None:
                # Server-only integration point. The provider receives only
                # self-declared inputs; it may return verified envelopes only
                # after independent evidence verification.
                enriched = trusted_provider(scheme.scheme_id, payload.vertical, facts)
                if isinstance(enriched, ApplicantFacts):
                    facts = enriched
            verifier = getattr(request.app.state, "attestation_verifier", None) or DatabaseAttestationVerifier(session)
            result = evaluate_eligibility_with_gates(
                scheme=scheme,
                rules=rules,
                sources=sources,
                applicant=facts,
                evaluation_date=evaluation_date,
                evaluated_at=evaluated_at,
                policy=policy,
                vertical=payload.vertical,
                attestation_verifier=verifier,
            )

            response = EligibilityEvaluationResponse.model_validate(
                {
                    "scheme_id": result.scheme_id,
                    "outcome": result.outcome,
                    "gates_passed": result.gates_passed,
                    "issues": result.issues,
                    "rule_ids": result.rule_ids,
                    "source_ids": result.source_ids,
                    "evaluation_date": evaluation_date,
                    "evaluated_at": evaluated_at,
                    "scheme_result": result.scheme_result,
                    "vertical": payload.vertical,
                    "authoritative": result.authoritative,
                }
            )
    except BaseException as error:
        evaluation_error = error
    finally:
        # FastAPI yield-dependency teardown occurs after endpoint execution in
        # the supported lifecycle, so close explicitly before choosing a
        # response and inspecting the checkin listener's request state.
        try:
            session.close()
        except Exception:
            cleanup_state.failed = True

    if cleanup_state.failed:
        raise HTTPException(
            status_code=500,
            detail="Eligibility evaluation could not complete safely.",
        ) from None
    if evaluation_error is not None:
        raise evaluation_error.with_traceback(evaluation_error.__traceback__)
    assert response is not None
    return response
