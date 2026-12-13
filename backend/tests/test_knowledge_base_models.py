import json
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import ValidationError as JSONSchemaValidationError
from pydantic import ValidationError

from app.schemas.knowledge_base import (
    CriterionDisposition,
    EligibilityRuleRecord,
    InventoryAttestation,
    PolicyClassification,
    PolicyCriterion,
    SchemeRecord,
    SourceRecord,
)
from app.schemas.knowledge_base.policy_inventory import criteria_digest

ROOT = Path(__file__).resolve().parents[2]
SCHEMA_DIR = ROOT / "knowledge-base" / "schemas"
SYNTHETIC_DIR = ROOT / "knowledge-base" / "examples" / "synthetic"

RECORD_CONFIG = {
    "schemes": ("scheme.schema.json", "scheme_id", SchemeRecord),
    "sources": ("source.schema.json", "source_id", SourceRecord),
    "eligibility-rules": (
        "eligibility-rule.schema.json",
        "rule_id",
        EligibilityRuleRecord,
    ),
}


def load_schema(record_type: str) -> dict[str, Any]:
    filename = RECORD_CONFIG[record_type][0]
    schema = json.loads((SCHEMA_DIR / filename).read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return schema


def validate_schema(record_type: str, record: dict[str, Any]) -> None:
    Draft202012Validator(
        load_schema(record_type), format_checker=FormatChecker()
    ).validate(record)


def test_json_schema_format_checkers_are_installed() -> None:
    assert "uri" in FormatChecker.checkers
    assert "date-time" in FormatChecker.checkers


def load_rule_fixture() -> dict[str, Any]:
    return json.loads(
        (SYNTHETIC_DIR / "eligibility-rules" / "RULE-KA-0001.json").read_text(
            encoding="utf-8"
        )
    )


@pytest.mark.parametrize("record_type", RECORD_CONFIG)
def test_synthetic_records_match_schema_pydantic_and_round_trip(record_type: str) -> None:
    _, id_field, model_type = RECORD_CONFIG[record_type]
    record_paths = sorted((SYNTHETIC_DIR / record_type).glob("*.json"))
    assert record_paths

    for path in record_paths:
        record = json.loads(path.read_text(encoding="utf-8"))
        assert path.stem == record[id_field]
        validate_schema(record_type, record)
        model = model_type.model_validate(record)
        serialized = model.model_dump(mode="json", exclude_unset=True)

        assert serialized == record
        validate_schema(record_type, serialized)
        assert model.model_dump(mode="json", exclude_unset=True).keys() == record.keys()


@pytest.mark.parametrize(
    ("record_type", "model_type", "folder", "id_field"),
    [
        ("schemes", SchemeRecord, "schemes", "scheme_id"),
        ("sources", SourceRecord, "sources", "source_id"),
        (
            "eligibility-rules",
            EligibilityRuleRecord,
            "eligibility-rules",
            "rule_id",
        ),
    ],
)
def test_all_synthetic_fixtures_are_unverified(
    record_type: str, model_type: type, folder: str, id_field: str
) -> None:
    del record_type
    for path in (SYNTHETIC_DIR / folder).glob("*.json"):
        record = json.loads(path.read_text(encoding="utf-8"))
        model = model_type.model_validate(record)
        assert model.verification_status.value == "unverified"
        assert record[id_field] == path.stem


def test_scheme_requires_review_metadata_only_when_reviewed() -> None:
    record = json.loads((SYNTHETIC_DIR / "schemes" / "SCH-KA-0001.json").read_text())
    record["verification_status"] = "reviewed"

    with pytest.raises(ValidationError, match="last_verified_at"):
        SchemeRecord.model_validate(record)

    record["last_verified_at"] = "2026-12-10T10:00:00+05:30"
    with pytest.raises(ValidationError, match="reviewed_by"):
        SchemeRecord.model_validate(record)

    record["reviewed_by"] = "reviewer-1"
    assert SchemeRecord.model_validate(record).verification_status.value == "reviewed"


def test_verified_source_requires_review_metadata() -> None:
    record = json.loads((SYNTHETIC_DIR / "sources" / "SRC-KA-0001.json").read_text())
    record["verification_status"] = "verified"

    with pytest.raises(ValidationError, match="reviewed_at"):
        SourceRecord.model_validate(record)

    record["reviewed_at"] = "2026-12-10T10:00:00+05:30"
    with pytest.raises(ValidationError, match="reviewed_by"):
        SourceRecord.model_validate(record)

    record["reviewed_by"] = "reviewer-1"
    assert SourceRecord.model_validate(record).verification_status.value == "verified"


def test_reviewed_rule_requires_review_metadata() -> None:
    record = load_rule_fixture()
    record["verification_status"] = "reviewed"

    with pytest.raises(ValidationError, match="reviewed_at"):
        EligibilityRuleRecord.model_validate(record)

    record["reviewed_at"] = "2026-12-10T10:00:00+05:30"
    with pytest.raises(ValidationError, match="reviewed_by"):
        EligibilityRuleRecord.model_validate(record)

    record["reviewed_by"] = "reviewer-1"
    assert EligibilityRuleRecord.model_validate(record).verification_status.value == "reviewed"


def test_unsupported_rule_requires_non_empty_reason() -> None:
    record = load_rule_fixture()
    record["evaluation_support"] = "unsupported"
    record["unsupported_reason"] = None

    with pytest.raises(ValidationError, match="unsupported_reason"):
        EligibilityRuleRecord.model_validate(record)

    record["unsupported_reason"] = " "
    # JSON Schema minLength=1 allows whitespace and the model mirrors that rule.
    validate_schema("eligibility-rules", record)
    assert EligibilityRuleRecord.model_validate(record).unsupported_reason == " "


VALID_OPERATOR_CASES = [
    ("equals", "string", "value"),
    ("equals", "number", 10),
    ("equals", "number", 10.5),
    ("equals", "integer", 10),
    ("equals", "boolean", True),
    ("not_equals", "string", "value"),
    ("not_equals", "number", 10),
    ("not_equals", "integer", 10),
    ("not_equals", "boolean", False),
    ("greater_than", "number", 10.5),
    ("greater_than", "integer", 10),
    ("greater_than_or_equal", "number", 10),
    ("greater_than_or_equal", "integer", 10),
    ("less_than", "number", 10.5),
    ("less_than", "integer", 10),
    ("less_than_or_equal", "number", 10),
    ("less_than_or_equal", "integer", 10),
    ("in", "string", ["a", "b"]),
    ("in", "number", [1, 2.5]),
    ("in", "integer", [1, 2]),
    ("in", "boolean", [True, False]),
    ("not_in", "string", ["a", "b"]),
    ("not_in", "number", [1, 2.5]),
    ("not_in", "integer", [1, 2]),
    ("not_in", "boolean", [True, False]),
    ("contains", "string", "substring"),
    ("contains", "string_array", "item"),
    ("contains", "number_array", 1.5),
    ("contains", "integer_array", 1),
    ("is_true", "boolean", True),
    ("is_false", "boolean", False),
]


@pytest.mark.parametrize(("operator", "field_type", "expected_value"), VALID_OPERATOR_CASES)
def test_all_supported_operator_combinations_match_schema(
    operator: str, field_type: str, expected_value: Any
) -> None:
    record = load_rule_fixture()
    record.update(
        operator=operator,
        field_type=field_type,
        expected_value=expected_value,
    )
    validate_schema("eligibility-rules", record)
    model = EligibilityRuleRecord.model_validate(record)
    assert model.operator.value == operator
    assert model.expected_value == expected_value


INVALID_OPERATOR_CASES = [
    ("equals", "integer", True),
    ("equals", "integer", "18"),
    ("equals", "number", True),
    ("equals", "boolean", 1),
    ("greater_than", "string", "a"),
    ("greater_than", "integer", 1.5),
    ("less_than", "boolean", False),
    ("in", "string", []),
    ("in", "integer", [1, True]),
    ("not_in", "number", [1, "2"]),
    ("contains", "boolean", True),
    ("contains", "number_array", "1"),
    ("contains", "integer_array", True),
    ("is_true", "boolean", False),
    ("is_false", "boolean", True),
]


@pytest.mark.parametrize(("operator", "field_type", "expected_value"), INVALID_OPERATOR_CASES)
def test_invalid_operator_combinations_are_rejected_by_schema_and_model(
    operator: str, field_type: str, expected_value: Any
) -> None:
    record = load_rule_fixture()
    record.update(
        operator=operator,
        field_type=field_type,
        expected_value=expected_value,
    )

    with pytest.raises(ValidationError):
        EligibilityRuleRecord.model_validate(record)
    with pytest.raises(JSONSchemaValidationError):
        validate_schema("eligibility-rules", record)


@pytest.mark.parametrize(
    ("record_type", "model_type", "fixture_path"),
    [
        (
            "schemes",
            SchemeRecord,
            SYNTHETIC_DIR / "schemes" / "SCH-KA-0001.json",
        ),
        (
            "sources",
            SourceRecord,
            SYNTHETIC_DIR / "sources" / "SRC-KA-0001.json",
        ),
        (
            "eligibility-rules",
            EligibilityRuleRecord,
            SYNTHETIC_DIR / "eligibility-rules" / "RULE-KA-0001.json",
        ),
    ],
)
def test_extra_fields_are_rejected_by_schema_and_model(
    record_type: str, model_type: type, fixture_path: Path
) -> None:
    record = json.loads(fixture_path.read_text(encoding="utf-8"))
    record["unexpected_contract_field"] = "must not be accepted"
    with pytest.raises(ValidationError):
        model_type.model_validate(record)
    with pytest.raises(JSONSchemaValidationError):
        validate_schema(record_type, record)


def test_nested_extra_fields_are_rejected_by_schema_and_model() -> None:
    record = json.loads((SYNTHETIC_DIR / "schemes" / "SCH-KA-0001.json").read_text())
    record["jurisdiction"]["unexpected"] = "not in the jurisdiction contract"
    with pytest.raises(ValidationError):
        SchemeRecord.model_validate(record)
    with pytest.raises(JSONSchemaValidationError):
        validate_schema("schemes", record)

def test_invalid_ids_dates_and_timestamps_are_rejected() -> None:
    invalid_id_cases = [
        ("schemes", SchemeRecord, "SCH-KA-0001.json", "scheme_id"),
        ("sources", SourceRecord, "SRC-KA-0001.json", "source_id"),
        (
            "eligibility-rules",
            EligibilityRuleRecord,
            "RULE-KA-0001.json",
            "rule_id",
        ),
    ]
    for record_type, model_type, filename, id_field in invalid_id_cases:
        record = json.loads((SYNTHETIC_DIR / record_type / filename).read_text())
        record[id_field] = "bad id"
        with pytest.raises(ValidationError):
            model_type.model_validate(record)
        with pytest.raises(JSONSchemaValidationError):
            validate_schema(record_type, record)

    rule = load_rule_fixture()
    for field, invalid_value in (("group_id", "A"), ("criterion_id", "Age"), ("field", "AgeYears")):
        record = {**rule, field: invalid_value}
        with pytest.raises(ValidationError):
            EligibilityRuleRecord.model_validate(record)
        with pytest.raises(JSONSchemaValidationError):
            validate_schema("eligibility-rules", record)

    scheme = json.loads((SYNTHETIC_DIR / "schemes" / "SCH-KA-0001.json").read_text())
    scheme["validity"]["effective_from"] = "2026-02-30"
    with pytest.raises(ValidationError):
        SchemeRecord.model_validate(scheme)
    with pytest.raises(JSONSchemaValidationError):
        validate_schema("schemes", scheme)

    source = json.loads((SYNTHETIC_DIR / "sources" / "SRC-KA-0001.json").read_text())
    source["retrieved_at"] = "2026-12-10T10:00:00"
    with pytest.raises(ValidationError):
        SourceRecord.model_validate(source)
    with pytest.raises(JSONSchemaValidationError):
        validate_schema("sources", source)

    source["retrieved_at"] = "not-a-timestamp"
    with pytest.raises(ValidationError):
        SourceRecord.model_validate(source)
    with pytest.raises(JSONSchemaValidationError):
        validate_schema("sources", source)


@pytest.mark.parametrize(
    ("record_type", "model_type", "filename", "field"),
    [
        ("schemes", SchemeRecord, "SCH-KA-0001.json", "record_version"),
        (
            "eligibility-rules",
            EligibilityRuleRecord,
            "RULE-KA-0001.json",
            "rule_version",
        ),
    ],
)
def test_integer_fields_reject_booleans_and_numeric_strings(
    record_type: str, model_type: type, filename: str, field: str
) -> None:
    record = json.loads((SYNTHETIC_DIR / record_type / filename).read_text())
    original = record[field]
    for value in (True, str(original)):
        record[field] = value
        with pytest.raises(ValidationError):
            model_type.model_validate(record)
        with pytest.raises(JSONSchemaValidationError):
            validate_schema(record_type, record)
    record[field] = original


def test_boolean_does_not_pass_as_numeric_benefit_amount() -> None:
    record = json.loads((SYNTHETIC_DIR / "schemes" / "SCH-KA-0001.json").read_text())
    for invalid_amount in (True, "1000"):
        record["benefits"][0]["amount"] = invalid_amount
        with pytest.raises(ValidationError, match="amount"):
            SchemeRecord.model_validate(record)
        with pytest.raises(JSONSchemaValidationError):
            validate_schema("schemes", record)


def test_noncanonical_category_is_rejected_by_schema_and_model() -> None:
    record = json.loads((SYNTHETIC_DIR / "schemes" / "SCH-KA-0001.json").read_text())
    record["categories"] = ["education", "made_up_category"]
    with pytest.raises(ValidationError):
        SchemeRecord.model_validate(record)
    with pytest.raises(JSONSchemaValidationError):
        validate_schema("schemes", record)


@pytest.mark.parametrize("invalid_uri", ["not-a-uri", "https://example.org/bad path", "https://example.org/%GG"])
def test_invalid_uris_are_rejected_by_schema_and_model(invalid_uri: str) -> None:
    record = json.loads((SYNTHETIC_DIR / "sources" / "SRC-KA-0001.json").read_text())
    record["url"] = invalid_uri
    with pytest.raises(ValidationError):
        SourceRecord.model_validate(record)
    with pytest.raises(JSONSchemaValidationError):
        validate_schema("sources", record)


def test_integer_application_step_rejects_boolean() -> None:
    record = json.loads((SYNTHETIC_DIR / "schemes" / "SCH-KA-0001.json").read_text())
    record["application_steps"][0]["step_number"] = True
    with pytest.raises(ValidationError):
        SchemeRecord.model_validate(record)
    with pytest.raises(JSONSchemaValidationError):
        validate_schema("schemes", record)


def test_legacy_payloads_default_to_incomplete_and_strong_evidence():
    scheme_record = json.loads((SYNTHETIC_DIR / "schemes" / "SCH-KA-0001.json").read_text())
    rule_record = json.loads((SYNTHETIC_DIR / "eligibility-rules" / "RULE-KA-0001.json").read_text())
    scheme = SchemeRecord.model_validate(scheme_record)
    rule = EligibilityRuleRecord.model_validate(rule_record)
    assert scheme.policy_inventory.scheme_wide.status.value == "incomplete"
    assert all(scope.status.value == "incomplete" for scope in scheme.policy_inventory.verticals.values())
    assert rule.minimum_evidence_level.value == "officially_verified"
    assert rule.fact_max_age_days is None


def test_inventory_and_evidence_schema_accepts_new_contract_fields():
    scheme_record = json.loads((SYNTHETIC_DIR / "schemes" / "SCH-KA-0001.json").read_text())
    rule_record = json.loads((SYNTHETIC_DIR / "eligibility-rules" / "RULE-KA-0001.json").read_text())
    scheme_record["policy_inventory"] = {
        "scheme_wide": {"status": "incomplete", "version": 1, "criteria": [], "attestation_history": []},
        "verticals": {},
    }
    rule_record["policy_scope"] = "scheme_wide"
    rule_record["minimum_evidence_level"] = "officially_verified"
    rule_record["fact_max_age_days"] = 30
    validate_schema("schemes", scheme_record)
    validate_schema("eligibility-rules", rule_record)
    SchemeRecord.model_validate(scheme_record)
    EligibilityRuleRecord.model_validate(rule_record)


def test_attestation_criteria_snapshot_is_json_schema_and_pydantic_validated():
    scheme_record = json.loads((SYNTHETIC_DIR / "schemes" / "SCH-KA-0001.json").read_text())
    criterion = PolicyCriterion(
        criterion_id="test_criterion",
        classification=PolicyClassification.MANDATORY_ELIGIBILITY,
        disposition=CriterionDisposition.UNRESOLVED,
        source_ids=["SRC-KA-0001"],
    )
    attestation = InventoryAttestation(
        version=1,
        scope="scheme_wide",
        criteria_snapshot=[criterion],
        criteria_digest=criteria_digest([criterion]),
        attested_at="2026-01-01T00:00:00Z",
        attested_by="test-reviewer",
    )
    scheme_record["policy_inventory"] = {
        "scheme_wide": {
            "status": "complete", "version": 1, "criteria": [criterion.model_dump(mode="json")],
            "attestation_history": [attestation.model_dump(mode="json")],
        },
        "verticals": {},
    }
    validate_schema("schemes", scheme_record)
    SchemeRecord.model_validate(scheme_record)


@pytest.mark.parametrize("classification", ["preference", "project_condition", "administrative_process"])
def test_nonmandatory_criteria_cannot_map_to_eligibility_rules(classification: str):
    scheme_record = json.loads((SYNTHETIC_DIR / "schemes" / "SCH-KA-0001.json").read_text())
    scheme_record["policy_inventory"] = {
        "scheme_wide": {
            "status": "incomplete", "version": 1, "attestation_history": [],
            "criteria": [{
                "criterion_id": "nonmandatory_test", "classification": classification,
                "disposition": "implemented", "source_ids": ["SRC-KA-0001"],
                "rule_ids": ["RULE-KA-0001"],
            }],
        },
        "verticals": {},
    }
    with pytest.raises(JSONSchemaValidationError):
        validate_schema("schemes", scheme_record)
    with pytest.raises(ValidationError):
        PolicyCriterion(
            criterion_id="nonmandatory_test", classification=classification, disposition="implemented",
            source_ids=["SRC-KA-0001"], rule_ids=["RULE-KA-0001"],
        )
