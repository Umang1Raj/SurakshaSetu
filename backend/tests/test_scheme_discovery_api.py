from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import event, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.db.base import Base
from app.db.models import EligibilityRuleORM, SchemeORM, SourceORM
from app.db.repositories import EligibilityRuleRepository, SchemeRepository, SourceRepository
from app.db.session import create_engine_for_url, get_db_session
from app.main import create_app
from app.schemas.knowledge_base import EligibilityRuleRecord, SchemeRecord, SourceRecord


ROOT = Path(__file__).resolve().parents[2]
SYNTHETIC = ROOT / "knowledge-base" / "examples" / "synthetic"
CURSOR_SECRET = "test-only-stable-secret-value-with-at-least-32-bytes"


def _json(path: str) -> dict[str, Any]:
    return json.loads((SYNTHETIC / path).read_text(encoding="utf-8"))


def _scheme(
    scheme_id: str = "SCH-KA-0001",
    *,
    name: str = "Student Support Scheme",
    official_name: str | None = "Education Assistance",
    summary: str = "Financial assistance for eligible learners.",
    categories: list[str] | None = None,
    level: str = "state",
    jurisdiction_name: str = "Karnataka",
    state_code: str | None = "KA",
    source_ids: list[str] | None = None,
    translations: dict[str, str] | None = None,
) -> SchemeRecord:
    data = _json("schemes/SCH-KA-0001.json")
    data.update(
        scheme_id=scheme_id,
        name=name,
        official_name=official_name,
        summary=summary,
        categories=categories or ["education"],
        jurisdiction={"level": level, "name": jurisdiction_name, "state_or_ut_code": state_code},
        source_ids=source_ids or ["SRC-KA-001"],
        eligibility_rule_ids=[],
        translations=translations or {},
        benefits=[],
        required_documents=[],
        application_steps=[],
        verification_status="unverified",
        last_verified_at=None,
        reviewed_by=None,
    )
    return SchemeRecord.model_validate(data)


def _source(source_id: str = "SRC-KA-001", *, status: str = "unverified") -> SourceRecord:
    data = _json("sources/SRC-KA-0001.json")
    data.update(
        source_id=source_id,
        title=f"Source {source_id}",
        url=f"https://example.gov.in/{source_id.lower()}",
        verification_status=status,
        reviewed_at="2026-01-01T00:00:00Z" if status == "verified" else None,
        reviewed_by="test reviewer" if status == "verified" else None,
        review_notes="private source review note",
        last_checked_at="2026-01-02T03:04:05Z",
    )
    return SourceRecord.model_validate(data)


def _decode_cursor(cursor: str) -> dict[str, Any]:
    raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4))
    return json.loads(raw)


def _encode_cursor_envelope(payload: Any, *, signature: str | None = None) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    if signature is None:
        signature = hmac.new(CURSOR_SECRET.encode("utf-8"), canonical, hashlib.sha256).hexdigest()
    envelope = {"payload": payload, "signature": signature}
    encoded = json.dumps(envelope, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(encoded).rstrip(b"=").decode("ascii")


def _base64_json(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _rule(scheme_id: str = "SCH-KA-0001", rule_id: str = "RULE-KA-001") -> EligibilityRuleRecord:
    data = _json("eligibility-rules/RULE-KA-0001.json")
    data.update(
        rule_id=rule_id,
        scheme_id=scheme_id,
        source_ids=["SRC-KA-001"],
        verification_status="unverified",
        reviewed_at=None,
        reviewed_by=None,
        notes="private rule review note",
    )
    return EligibilityRuleRecord.model_validate(data)


@pytest.fixture
def discovery_api(tmp_path: Path):
    database_url = f"sqlite:///{(tmp_path / 'scheme-discovery.db').as_posix()}"
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=database_url,
        scheme_search_cursor_secret=CURSOR_SECRET,
    )
    app = create_app(settings)
    engine = create_engine_for_url(database_url)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_session():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_session
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            yield client, factory, engine
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def _seed(
    factory: sessionmaker[Session],
    schemes: list[SchemeRecord],
    sources: list[SourceRecord] | None = None,
    rules: list[EligibilityRuleRecord] | None = None,
) -> None:
    with factory.begin() as session:
        for scheme in schemes:
            SchemeRepository(session).create(scheme)
        for source in sources or []:
            SourceRepository(session).create(source)
        for rule in rules or []:
            EligibilityRuleRepository(session).create(rule)


def test_search_matches_name_official_name_and_summary_case_insensitively(discovery_api) -> None:
    client, factory, _ = discovery_api
    _seed(
        factory,
        [
            _scheme("SCH-KA-001", name="Student benefit"),
            _scheme("SCH-KA-002", name="Scholarship", official_name="EDUCATION GRANT"),
            _scheme("SCH-KA-003", name="Learner support", official_name=None, summary="For WOMEN learners"),
        ],
    )

    for query, expected in (
        ("STUDENT", "SCH-KA-001"),
        ("education grant", "SCH-KA-002"),
        ("women", "SCH-KA-003"),
    ):
        response = client.post("/api/v1/schemes/search", json={"query": query})
        assert response.status_code == 200
        assert [item["scheme_id"] for item in response.json()["items"]] == [expected]


def test_search_categories_match_any_and_jurisdiction_filters_are_anded(discovery_api) -> None:
    client, factory, _ = discovery_api
    _seed(
        factory,
        [
            _scheme("SCH-KA-001", categories=["health"], level="state", state_code="KA"),
            _scheme("SCH-KA-002", categories=["education"], level="state", state_code="KA"),
            _scheme("SCH-KA-003", categories=["education"], level="central", jurisdiction_name="India", state_code=None),
        ],
    )

    response = client.post(
        "/api/v1/schemes/search",
        json={
            "categories": ["health", "education"],
            "jurisdiction": {"level": "state", "name": "KARNATAKA", "state_or_ut_code": "ka"},
        },
    )
    assert response.status_code == 200
    assert [item["scheme_id"] for item in response.json()["items"]] == ["SCH-KA-001", "SCH-KA-002"]


def test_search_localizes_name_and_falls_back_to_canonical_name(discovery_api) -> None:
    client, factory, _ = discovery_api
    _seed(
        factory,
        [
            _scheme("SCH-KA-001", name="Canonical one", translations={"hi": "स्थानीय नाम"}),
            _scheme("SCH-KA-002", name="Canonical two"),
        ],
    )
    response = client.post("/api/v1/schemes/search", json={"language": "hi"})
    assert response.status_code == 200
    assert [item["name"] for item in response.json()["items"]] == ["स्थानीय नाम", "Canonical two"]


def test_search_cursor_is_stable_keyset_and_bound_to_filters(discovery_api) -> None:
    client, factory, _ = discovery_api
    _seed(factory, [_scheme(f"SCH-KA-00{n}") for n in range(1, 5)])

    first = client.post("/api/v1/schemes/search", json={"limit": 2})
    assert first.status_code == 200
    first_body = first.json()
    assert [item["scheme_id"] for item in first_body["items"]] == ["SCH-KA-001", "SCH-KA-002"]
    assert first_body["next_cursor"]

    second = client.post(
        "/api/v1/schemes/search", json={"limit": 2, "cursor": first_body["next_cursor"]}
    )
    assert second.status_code == 200
    second_body = second.json()
    assert [item["scheme_id"] for item in second_body["items"]] == ["SCH-KA-003", "SCH-KA-004"]
    assert second_body["next_cursor"] is None
    assert not ({item["scheme_id"] for item in first_body["items"]} & {item["scheme_id"] for item in second_body["items"]})

    changed_filter = client.post(
        "/api/v1/schemes/search", json={"query": "different", "cursor": first_body["next_cursor"]}
    )
    assert changed_filter.status_code == 400


def test_cursor_rejects_edited_anchor_that_legacy_cursor_would_accept(discovery_api) -> None:
    client, factory, _ = discovery_api
    _seed(factory, [_scheme(f"SCH-KA-00{n}") for n in range(1, 4)])
    first = client.post("/api/v1/schemes/search", json={"limit": 1})
    original_token = first.json()["next_cursor"]
    envelope = _decode_cursor(original_token)
    edited_anchor = "SCH-KA-999"

    # The old format checked only the unchanged filter hash and parsed anchor,
    # so editing `after` alone would have passed its validation.
    legacy_payload = {
        "version": 1,
        "after": edited_anchor,
        "filters": envelope["payload"]["filters"],
    }
    assert re.fullmatch(r"[A-Z0-9][A-Z0-9._-]{2,63}", legacy_payload["after"])
    assert legacy_payload["filters"] == envelope["payload"]["filters"]
    legacy_token = _base64_json(legacy_payload)
    assert client.post("/api/v1/schemes/search", json={"limit": 1, "cursor": legacy_token}).status_code == 400

    tampered = dict(envelope["payload"], after=edited_anchor)
    tampered_token = _encode_cursor_envelope(tampered, signature=envelope["signature"])
    response = client.post("/api/v1/schemes/search", json={"limit": 1, "cursor": tampered_token})
    assert response.status_code == 400
    assert "SCH-KA-999" not in response.text


def test_cursor_rejects_bad_signatures_and_malformed_encodings(discovery_api) -> None:
    client, factory, _ = discovery_api
    _seed(factory, [_scheme(f"SCH-KA-00{n}") for n in range(1, 4)])
    valid = client.post("/api/v1/schemes/search", json={"limit": 1}).json()["next_cursor"]
    envelope = _decode_cursor(valid)
    tampered_signature = _encode_cursor_envelope(
        envelope["payload"], signature="0" * 64
    )
    malformed_json = base64.urlsafe_b64encode(b"{not-json").rstrip(b"=").decode("ascii")

    for cursor in ("%%%", malformed_json, tampered_signature):
        response = client.post("/api/v1/schemes/search", json={"limit": 1, "cursor": cursor})
        assert response.status_code == 400
        assert cursor not in response.text


def test_cursor_strictly_rejects_malformed_payload_shapes_and_types(discovery_api) -> None:
    client, factory, _ = discovery_api
    _seed(factory, [_scheme(f"SCH-KA-00{n}") for n in range(1, 4)])
    valid = client.post("/api/v1/schemes/search", json={"limit": 1}).json()["next_cursor"]
    payload = _decode_cursor(valid)["payload"]
    malformed_payloads = (
        {**payload, "unexpected": "key"},
        {key: value for key, value in payload.items() if key != "after"},
        {**payload, "version": True},
        {**payload, "limit": "1"},
        {**payload, "language": 12},
        {**payload, "after": "bad id"},
    )
    for malformed in malformed_payloads:
        cursor = _encode_cursor_envelope(malformed)
        response = client.post("/api/v1/schemes/search", json={"limit": 1, "cursor": cursor})
        assert response.status_code == 400
        assert cursor not in response.text

    outer_payload = {**_decode_cursor(valid), "unexpected": "key"}
    encoded_outer = base64.urlsafe_b64encode(
        json.dumps(outer_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).rstrip(b"=").decode("ascii")
    assert client.post("/api/v1/schemes/search", json={"limit": 1, "cursor": encoded_outer}).status_code == 400


@pytest.mark.parametrize(
    "change",
    [
        {"query": "changed"},
        {"categories": ["health"]},
        {"jurisdiction": {"level": "state"}},
        {"language": "hi"},
        {"limit": 2},
    ],
)
def test_cursor_rejects_reuse_with_different_search_identity(discovery_api, change) -> None:
    client, factory, _ = discovery_api
    _seed(factory, [_scheme(f"SCH-KA-00{n}") for n in range(1, 4)])
    first = client.post("/api/v1/schemes/search", json={"limit": 1})
    cursor = first.json()["next_cursor"]
    changed_request = {**change, "cursor": cursor}
    assert client.post("/api/v1/schemes/search", json=changed_request).status_code == 400


def test_search_cursor_requires_configured_stable_secret(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=f"sqlite:///{(tmp_path / 'no-cursor-secret.db').as_posix()}",
        scheme_search_cursor_secret=None,
    )
    response = TestClient(create_app(settings), raise_server_exceptions=False).post(
        "/api/v1/schemes/search", json={}
    )
    assert response.status_code == 503
    assert "secret" not in response.text.lower()
    assert not (tmp_path / "no-cursor-secret.db").exists()

    with pytest.raises(ValidationError):
        Settings(_env_file=None, scheme_search_cursor_secret="too-short")


def test_search_empty_catalog_no_match_invalid_cursor_and_invalid_input(discovery_api) -> None:
    client, _, _ = discovery_api
    empty = client.post("/api/v1/schemes/search", json={})
    assert empty.status_code == 200
    assert empty.json() == {"items": [], "next_cursor": None}

    no_match = client.post("/api/v1/schemes/search", json={"query": "no such program"})
    assert no_match.status_code == 200
    assert no_match.json()["items"] == []

    invalid_cursor = client.post("/api/v1/schemes/search", json={"cursor": "not-a-cursor"})
    assert invalid_cursor.status_code == 400
    assert "not-a-cursor" not in invalid_cursor.text

    for invalid in (
        {"limit": 0},
        {"limit": 51},
        {"limit": True},
        {"query": "x" * 201},
        {"categories": ["education", "education"]},
        {"jurisdiction": {}},
        {"unexpected": "field"},
    ):
        response = client.post("/api/v1/schemes/search", json=invalid)
        assert response.status_code == 422, invalid


def test_search_returns_source_refs_with_status_and_missing_ids(discovery_api) -> None:
    client, factory, _ = discovery_api
    _seed(
        factory,
        [_scheme(source_ids=["SRC-KA-001", "SRC-KA-002"])],
        [_source("SRC-KA-001", status="unverified")],
    )

    response = client.post("/api/v1/schemes/search", json={})
    assert response.status_code == 200
    item = response.json()["items"][0]
    assert item["sources"] == [
        {
            "source_id": "SRC-KA-001",
            "title": "Source SRC-KA-001",
            "url": "https://example.gov.in/src-ka-001",
            "verification_status": "unverified",
        }
    ]
    assert item["missing_source_ids"] == ["SRC-KA-002"]


@pytest.mark.parametrize(
    "status", ["verified", "unverified", "unavailable", "superseded", "conflicting"]
)
def test_search_preserves_all_source_verification_states(discovery_api, status: str) -> None:
    client, factory, _ = discovery_api
    _seed(factory, [_scheme()], [_source(status=status)])

    response = client.post("/api/v1/schemes/search", json={})
    assert response.status_code == 200
    assert response.json()["items"][0]["sources"][0]["verification_status"] == status


@pytest.mark.parametrize(
    "status", ["verified", "unverified", "unavailable", "superseded", "conflicting"]
)
def test_details_preserves_all_source_verification_states(discovery_api, status: str) -> None:
    client, factory, _ = discovery_api
    _seed(factory, [_scheme()], [_source(status=status)])

    response = client.get("/api/v1/schemes/SCH-KA-0001")
    assert response.status_code == 200
    assert response.json()["sources"][0]["verification_status"] == status


def test_details_reports_missing_sources_from_every_nested_record_type(discovery_api) -> None:
    client, factory, _ = discovery_api
    scheme_data = _json("schemes/SCH-KA-0001.json")
    scheme_data.update(
        scheme_id="SCH-KA-001",
        source_ids=["SRC-KA-PRESENT"],
        eligibility_rule_ids=["RULE-KA-001"],
        benefits=[
            {
                "description": "Canonical benefit",
                "amount": 500,
                "currency": "INR",
                "frequency": "monthly",
                "source_ids": ["SRC-KA-BENEFIT-MISSING"],
            }
        ],
        required_documents=[
            {
                "name": "Canonical document",
                "requirement_type": "required",
                "notes": None,
                "source_ids": ["SRC-KA-DOCUMENT-MISSING"],
            }
        ],
        application_steps=[
            {
                "step_number": 1,
                "instruction": "Canonical step",
                "url": None,
                "source_ids": ["SRC-KA-STEP-MISSING"],
            }
        ],
    )
    scheme = SchemeRecord.model_validate(scheme_data)
    rule_data = _json("eligibility-rules/RULE-KA-0001.json")
    rule_data.update(
        rule_id="RULE-KA-001",
        scheme_id=scheme.scheme_id,
        source_ids=["SRC-KA-RULE-MISSING"],
        reviewed_by=None,
    )
    rule = EligibilityRuleRecord.model_validate(rule_data)
    _seed(factory, [scheme], [_source("SRC-KA-PRESENT")], [rule])

    response = client.get(f"/api/v1/schemes/{scheme.scheme_id}")

    assert response.status_code == 200
    body = response.json()
    assert body["benefits"][0]["description"] == scheme.benefits[0].description
    assert body["required_documents"][0]["name"] == scheme.required_documents[0].name
    assert body["application_steps"][0]["instruction"] == scheme.application_steps[0].instruction
    assert body["eligibility_criteria"][0]["source_ids"] == ["SRC-KA-RULE-MISSING"]
    assert body["missing_source_ids"] == [
        "SRC-KA-BENEFIT-MISSING",
        "SRC-KA-DOCUMENT-MISSING",
        "SRC-KA-RULE-MISSING",
        "SRC-KA-STEP-MISSING",
    ]


def test_source_repository_get_many_uses_one_select_for_multiple_ids(discovery_api) -> None:
    _, factory, engine = discovery_api
    records = [_source(f"SRC-KA-00{number}") for number in range(1, 4)]
    _seed(factory, [], records)
    source_selects: list[str] = []

    def count_source_selects(conn, cursor, statement, parameters, context, executemany):
        normalized = statement.lstrip().lower()
        if normalized.startswith("select") and "sources" in normalized:
            source_selects.append(statement)

    event.listen(engine, "before_cursor_execute", count_source_selects)
    try:
        with factory() as session:
            found = SourceRepository(session).get_many(
                [records[2].source_id, records[0].source_id, records[2].source_id, "SRC-KA-MISSING"]
            )
    finally:
        event.remove(engine, "before_cursor_execute", count_source_selects)

    assert len(source_selects) == 1
    assert [record.source_id for record in found] == [records[0].source_id, records[2].source_id]
    assert all(isinstance(record, SourceRecord) for record in found)


def test_details_returns_nested_content_rule_and_source_provenance_without_internal_fields(discovery_api) -> None:
    client, factory, _ = discovery_api
    scheme_data = _json("schemes/SCH-KA-0001.json")
    scheme_data.update(
        scheme_id="SCH-KA-001",
        source_ids=["SRC-KA-001", "SRC-KA-MISSING"],
        eligibility_rule_ids=["RULE-KA-001"],
        benefits=[{"description": "Monthly support", "amount": 500, "currency": "INR", "frequency": "monthly", "source_ids": ["SRC-KA-001"]}],
        required_documents=[{"name": "Identity document", "requirement_type": "required", "notes": "Bring original", "source_ids": ["SRC-KA-MISSING"]}],
        application_steps=[{"step_number": 1, "instruction": "Apply online", "url": "https://example.gov.in/apply", "source_ids": ["SRC-KA-001"]}],
        verification_status="reviewed",
        last_verified_at="2026-01-01T00:00:00Z",
        reviewed_by="private-reviewer-account",
        notes="private scheme reviewer note",
    )
    scheme = SchemeRecord.model_validate(scheme_data)
    rule = _rule(scheme_id=scheme.scheme_id)
    source_data = _json("sources/SRC-KA-0001.json")
    source_data.update(
        source_id="SRC-KA-001",
        verification_status="unverified",
        reviewed_at=None,
        reviewed_by="private-source-reviewer",
        review_notes="private source review note",
        language="en",
        evidence_location="section 2",
        last_checked_at="2026-01-02T03:04:05Z",
    )
    source = SourceRecord.model_validate(source_data)
    _seed(factory, [scheme], [source], [rule])

    response = client.get(f"/api/v1/schemes/{scheme.scheme_id}")
    assert response.status_code == 200
    body = response.json()
    assert body["benefits"][0]["amount"] == 500
    assert body["eligibility_criteria"][0]["criterion_id"] == rule.criterion_id
    assert body["missing_rule_ids"] == []
    assert body["eligibility_criteria"][0]["description"] == rule.description
    assert body["eligibility_criteria"][0]["field"] == rule.field
    assert body["eligibility_criteria"][0]["field_type"] == rule.field_type.value
    assert body["eligibility_criteria"][0]["operator"] == rule.operator.value
    assert body["eligibility_criteria"][0]["expected_value"] == rule.expected_value
    assert body["eligibility_criteria"][0]["evaluation_support"] == rule.evaluation_support.value
    assert body["eligibility_criteria"][0]["verification_status"] == rule.verification_status.value
    assert body["eligibility_criteria"][0]["effective_from"] == (
        str(rule.effective_from) if rule.effective_from else None
    )
    assert body["eligibility_criteria"][0]["source_ids"] == ["SRC-KA-001"]
    assert body["required_documents"][0]["source_ids"] == ["SRC-KA-MISSING"]
    assert body["application_steps"][0]["step_number"] == 1
    assert body["sources"][0]["verification_status"] == "unverified"
    assert body["sources"][0]["publisher"] == source.publisher
    assert body["sources"][0]["source_type"] == source.source_type.value
    assert body["sources"][0]["jurisdiction"]["name"] == source.jurisdiction.name
    assert body["sources"][0]["published_at"] == (
        str(source.published_at) if source.published_at else None
    )
    assert body["sources"][0]["retrieved_at"] == source.retrieved_at.isoformat().replace("+00:00", "Z")
    assert body["sources"][0]["last_checked_at"] == "2026-01-02T03:04:05Z"
    assert body["sources"][0]["evidence_location"] == "section 2"
    assert body["missing_source_ids"] == ["SRC-KA-MISSING"]
    response_text = response.text
    assert "private-reviewer-account" not in response_text
    assert "private-source-reviewer" not in response_text
    assert "private scheme reviewer note" not in response_text
    assert "private source review note" not in response_text


def test_details_unknown_scheme_is_404_and_empty_optional_collections_are_returned(discovery_api) -> None:
    client, factory, _ = discovery_api
    _seed(factory, [_scheme("SCH-KA-001", source_ids=["SRC-KA-001"])], [_source()])

    missing = client.get("/api/v1/schemes/SCH-KA-999")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "not_found"

    response = client.get("/api/v1/schemes/SCH-KA-001")
    assert response.status_code == 200
    body = response.json()
    assert body["benefits"] == []
    assert body["eligibility_criteria"] == []
    assert body["missing_rule_ids"] == []
    assert body["required_documents"] == []
    assert body["application_steps"] == []


def test_details_only_returns_referenced_same_scheme_rules_and_reports_unresolved_ids(discovery_api) -> None:
    client, factory, _ = discovery_api
    scheme_data = _json("schemes/SCH-KA-0001.json")
    scheme_data.update(
        scheme_id="SCH-KA-001",
        source_ids=["SRC-KA-001"],
        eligibility_rule_ids=["RULE-KA-001", "RULE-KA-003", "RULE-KA-MISSING"],
        benefits=[],
        required_documents=[],
        application_steps=[],
    )
    scheme = SchemeRecord.model_validate(scheme_data)
    other_scheme = _scheme("SCH-KA-002")
    referenced_rule = _rule(scheme.scheme_id, "RULE-KA-001")
    unreferenced_rule = _rule(scheme.scheme_id, "RULE-KA-002")
    cross_scheme_rule = _rule(other_scheme.scheme_id, "RULE-KA-003")
    _seed(factory, [scheme, other_scheme], [_source()], [referenced_rule, unreferenced_rule, cross_scheme_rule])

    response = client.get(f"/api/v1/schemes/{scheme.scheme_id}")
    assert response.status_code == 200
    body = response.json()
    assert [item["rule_id"] for item in body["eligibility_criteria"]] == ["RULE-KA-001"]
    assert body["missing_rule_ids"] == ["RULE-KA-003", "RULE-KA-MISSING"]


def test_discovery_endpoints_do_not_modify_database_records(discovery_api) -> None:
    client, factory, _ = discovery_api
    _seed(factory, [_scheme(source_ids=["SRC-KA-001"])], [_source()], [_rule()])

    def snapshot() -> tuple[tuple[tuple[Any, ...], ...], ...]:
        with factory() as session:
            def rows(model: Any, order_by: Any) -> tuple[tuple[Any, ...], ...]:
                records = session.scalars(select(model).order_by(order_by))
                return tuple(
                    tuple(getattr(record, column.name) for column in model.__table__.columns)
                    for record in records
                )

            return (
                rows(SchemeORM, SchemeORM.scheme_id),
                rows(SourceORM, SourceORM.source_id),
                rows(EligibilityRuleORM, EligibilityRuleORM.rule_id),
            )

    before = snapshot()
    assert client.post("/api/v1/schemes/search", json={}).status_code == 200
    assert client.get("/api/v1/schemes/SCH-KA-0001").status_code == 200
    assert snapshot() == before


def _enable_wal(engine) -> None:
    with engine.connect() as connection:
        assert connection.exec_driver_sql("PRAGMA journal_mode=WAL").scalar_one().lower() == "wal"


def _mark_source_unavailable(factory, source_id: str) -> int:
    with factory.begin() as session:
        dbapi_connection = session.connection().connection.driver_connection
        current = SourceRepository(session).get(source_id)
        updated = current.model_dump(mode="json")
        updated["verification_status"] = "unavailable"
        SourceRepository(session).update(SourceRecord.model_validate(updated))
        return id(dbapi_connection)


def test_search_uses_one_wal_snapshot_for_scheme_page_and_sources(discovery_api, monkeypatch) -> None:
    client, factory, engine = discovery_api
    _enable_wal(engine)
    scheme = _scheme()
    source = _source(status="verified")
    _seed(factory, [scheme], [source])

    schemes_loaded = Event()
    resume_search = Event()
    reader_connection_ids: list[int] = []
    original_search = SchemeRepository.search

    def pause_after_scheme_page(repository, **kwargs):
        result = original_search(repository, **kwargs)
        dbapi_connection = repository.session.connection().connection.driver_connection
        assert dbapi_connection.in_transaction
        reader_connection_ids.append(id(dbapi_connection))
        schemes_loaded.set()
        if not resume_search.wait(timeout=10):
            raise TimeoutError("concurrent writer did not finish")
        return result

    monkeypatch.setattr(SchemeRepository, "search", pause_after_scheme_page)
    with ThreadPoolExecutor(max_workers=1) as executor:
        response_future = executor.submit(client.post, "/api/v1/schemes/search", json={})
        try:
            assert schemes_loaded.wait(timeout=10), "search did not read its scheme page"
            writer_connection_id = _mark_source_unavailable(factory, source.source_id)
            assert writer_connection_id != reader_connection_ids[0]
        finally:
            resume_search.set()
        response = response_future.result(timeout=15)

    assert response.status_code == 200
    assert response.json()["items"][0]["sources"][0]["verification_status"] == "verified"
    with factory() as session:
        assert SourceRepository(session).get(source.source_id).verification_status.value == "unavailable"


def test_details_uses_one_wal_snapshot_for_scheme_rules_and_sources(discovery_api, monkeypatch) -> None:
    client, factory, engine = discovery_api
    _enable_wal(engine)
    scheme = _scheme()
    rule = _rule()
    scheme = scheme.model_copy(update={"eligibility_rule_ids": [rule.rule_id]})
    source = _source(status="verified")
    _seed(factory, [scheme], [source], [rule])

    scheme_loaded = Event()
    resume_details = Event()
    reader_connection_ids: list[int] = []
    original_get = SchemeRepository.get

    def pause_after_scheme_read(repository, requested_scheme_id: str):
        scheme_record = original_get(repository, requested_scheme_id)
        dbapi_connection = repository.session.connection().connection.driver_connection
        assert dbapi_connection.in_transaction
        reader_connection_ids.append(id(dbapi_connection))
        scheme_loaded.set()
        if not resume_details.wait(timeout=10):
            raise TimeoutError("concurrent writer did not finish")
        return scheme_record

    monkeypatch.setattr(SchemeRepository, "get", pause_after_scheme_read)
    with ThreadPoolExecutor(max_workers=1) as executor:
        response_future = executor.submit(client.get, f"/api/v1/schemes/{scheme.scheme_id}")
        try:
            assert scheme_loaded.wait(timeout=10), "details did not read its scheme"
            writer_connection_id = _mark_source_unavailable(factory, source.source_id)
            assert writer_connection_id != reader_connection_ids[0]
        finally:
            resume_details.set()
        response = response_future.result(timeout=15)

    assert response.status_code == 200
    assert [criterion["rule_id"] for criterion in response.json()["eligibility_criteria"]] == [rule.rule_id]
    assert response.json()["sources"][0]["verification_status"] == "verified"
    with factory() as session:
        assert SourceRepository(session).get(source.source_id).verification_status.value == "unavailable"
