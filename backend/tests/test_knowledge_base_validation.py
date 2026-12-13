"""Focused tests for the reusable production knowledge-base validator."""

import json
import importlib.util
import shutil
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, FormatChecker
from pydantic import ValidationError

from app.schemas.knowledge_base import SchemeRecord
from app.services.knowledge_base_validation import validate_dataset

ROOT = Path(__file__).resolve().parents[2]
KB = ROOT / "knowledge-base"
SYNTHETIC = KB / "examples" / "synthetic"


@pytest.fixture
def kb_dir(tmp_path: Path) -> Path:
    target = tmp_path / "knowledge-base"
    shutil.copytree(KB / "schemas", target / "schemas")
    for folder in ("schemes", "sources", "eligibility-rules"):
        (target / folder).mkdir(parents=True)
    (target / "examples" / "synthetic").mkdir(parents=True)
    return target


def copy_fixture(kb_dir: Path, kind: str, record_id: str) -> Path:
    destination = kb_dir / kind / f"{record_id}.json"
    shutil.copyfile(SYNTHETIC / kind / f"{record_id}.json", destination)
    return destination


def copy_synthetic(kb_dir: Path, kind: str, record_id: str) -> Path:
    destination = kb_dir / "examples" / "synthetic" / kind / f"{record_id}.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(SYNTHETIC / kind / f"{record_id}.json", destination)
    return destination


def populate_valid(kb_dir: Path) -> None:
    copy_fixture(kb_dir, "schemes", "SCH-KA-0001")
    copy_fixture(kb_dir, "sources", "SRC-KA-0001")
    for rule_id in ("RULE-KA-0001", "RULE-KA-0002", "RULE-KA-0003"):
        copy_fixture(kb_dir, "eligibility-rules", rule_id)


def add_custom_pydantic_failure(kb_dir: Path) -> Path:
    """Build schema-valid scheme data rejected by Benefit's custom validator.

    JSON Schema's currency pattern accepts a final newline before ``$``;
    Pydantic's custom model validator correctly rejects it. The sentinel is
    placed in the same nested input so an unsanitized ValidationError repr
    would disclose rejected record content.
    """
    populate_valid(kb_dir)
    path = kb_dir / "schemes" / "SCH-KA-0001.json"
    record = read(path)
    record["benefits"][0]["currency"] = "INR\n"
    record["benefits"][0]["description"] = "sentinel-content"
    write(path, record)

    schema = read(KB / "schemas" / "scheme.schema.json")
    assert Draft202012Validator(schema, format_checker=FormatChecker()).is_valid(record)
    with pytest.raises(ValidationError) as original_error:
        SchemeRecord.model_validate(record)
    # Prove this exercises Pydantic's model validator and that an unsanitized
    # ValidationError would reveal both its custom message and rejected input.
    assert "currency must be a three-letter uppercase code" in str(original_error.value)
    original_entry = original_error.value.errors(include_input=True)[0]
    assert original_entry["input"]["description"] == "sentinel-content"
    return path


def read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value), encoding="utf-8")


def test_valid_production_records_return_typed_models(kb_dir: Path) -> None:
    populate_valid(kb_dir)
    result = validate_dataset(kb_dir)
    assert set(result.schemes) == {"SCH-KA-0001"}
    assert set(result.sources) == {"SRC-KA-0001"}
    assert len(result.rules) == 3
    assert result.schemes["SCH-KA-0001"].translations["en"]


def test_empty_production_folders_are_valid_and_synthetic_is_excluded(kb_dir: Path) -> None:
    shutil.copyfile(
        SYNTHETIC / "schemes" / "SCH-KA-0001.json",
        kb_dir / "examples" / "synthetic" / "SCH-KA-0001.json",
    )
    result = validate_dataset(kb_dir)
    assert result.schemes == result.sources == result.rules == {}


def test_invalid_json_reports_affected_file(kb_dir: Path) -> None:
    path = kb_dir / "schemes" / "broken.json"
    path.write_text("{bad json", encoding="utf-8")
    with pytest.raises(ValueError, match="broken.json.*invalid JSON at line"):
        validate_dataset(kb_dir)


def test_json_schema_failure_reports_file_and_field(kb_dir: Path) -> None:
    path = copy_fixture(kb_dir, "schemes", "SCH-KA-0001")
    record = read(path)
    record["unexpected"] = "sentinel-content"
    write(path, record)
    with pytest.raises(ValueError) as error:
        validate_dataset(kb_dir)
    diagnostic = str(error.value)
    assert "SCH-KA-0001.json" in diagnostic
    assert "/unexpected" in diagnostic
    assert "additionalProperties" in diagnostic
    assert "sentinel-content" not in diagnostic
    assert error.value.__suppress_context__


def test_pydantic_validation_failure_is_reported(kb_dir: Path) -> None:
    populate_valid(kb_dir)
    path = copy_fixture(kb_dir, "schemes", "SCH-KA-0001")
    record = read(path)
    record["categories"] = ["education", "sentinel-content"]
    write(path, record)
    # Relax only the temporary copied schema to exercise the second validation
    # boundary independently; the canonical Pydantic model still rejects this.
    schema_path = kb_dir / "schemas" / "scheme.schema.json"
    schema = read(schema_path)
    schema["properties"]["categories"].pop("uniqueItems", None)
    schema["properties"]["categories"]["items"].pop("enum", None)
    write(schema_path, schema)
    with pytest.raises(ValueError) as error:
        validate_dataset(kb_dir)
    diagnostic = str(error.value)
    assert "SCH-KA-0001.json" in diagnostic
    assert "/categories/1" in diagnostic
    assert "Pydantic error 'enum'" in diagnostic
    assert "sentinel-content" not in diagnostic
    assert error.value.__suppress_context__


def test_filename_id_mismatch_and_duplicate_ids_fail(kb_dir: Path) -> None:
    path = copy_fixture(kb_dir, "schemes", "SCH-KA-0001")
    path.rename(path.with_name("wrong-name.json"))
    with pytest.raises(ValueError, match="filename does not match record ID field 'scheme_id'"):
        validate_dataset(kb_dir)

    copy_fixture(kb_dir, "schemes", "SCH-KA-0001")
    nested = kb_dir / "schemes" / "nested"
    nested.mkdir()
    shutil.copyfile(path.with_name("SCH-KA-0001.json"), nested / "SCH-KA-0001.json")
    with pytest.raises(ValueError, match="duplicate record ID in field 'scheme_id'"):
        validate_dataset(kb_dir)


@pytest.mark.parametrize("case", ["missing_source", "missing_rule", "wrong_parent"])
def test_missing_and_mismatched_references_fail(kb_dir: Path, case: str) -> None:
    populate_valid(kb_dir)
    scheme_path = kb_dir / "schemes" / "SCH-KA-0001.json"
    scheme = read(scheme_path)
    if case == "missing_source":
        scheme["source_ids"] = ["SRC-MISSING"]
    elif case == "missing_rule":
        scheme["eligibility_rule_ids"] = ["RULE-MISSING"]
    else:
        rule_path = kb_dir / "eligibility-rules" / "RULE-KA-0001.json"
        rule = read(rule_path)
        rule["scheme_id"] = "SCH-KA-0002"
        write(rule_path, rule)
    write(scheme_path, scheme)
    with pytest.raises(ValueError, match="unresolved reference|different scheme"):
        validate_dataset(kb_dir)


def test_nested_source_reference_and_supersession_references_fail(kb_dir: Path) -> None:
    populate_valid(kb_dir)
    scheme_path = kb_dir / "schemes" / "SCH-KA-0001.json"
    scheme = read(scheme_path)
    scheme["benefits"][0]["source_ids"] = ["SRC-NOPE"]
    write(scheme_path, scheme)
    with pytest.raises(ValueError, match="benefit: unresolved reference"):
        validate_dataset(kb_dir)


def test_rule_operator_mismatch_and_group_operator_consistency(kb_dir: Path) -> None:
    populate_valid(kb_dir)
    second_path = kb_dir / "eligibility-rules" / "RULE-KA-0002.json"
    second = read(second_path)
    second.update(group_id="APPLICANT_PROFILE", group_operator="any_of")
    write(second_path, second)
    with pytest.raises(ValueError, match="mixed group_operator"):
        validate_dataset(kb_dir)


def test_production_cannot_resolve_source_from_synthetic_directory(kb_dir: Path) -> None:
    scheme = copy_fixture(kb_dir, "schemes", "SCH-KA-0001")
    # The source exists only under examples/synthetic, never in production/sources.
    shutil.copyfile(
        SYNTHETIC / "sources" / "SRC-KA-0001.json",
        kb_dir / "examples" / "synthetic" / "SRC-KA-0001.json",
    )
    assert scheme.exists()
    with pytest.raises(ValueError, match="unresolved reference"):
        validate_dataset(kb_dir)


def test_include_synthetic_does_not_resolve_production_source_from_synthetic(kb_dir: Path) -> None:
    copy_fixture(kb_dir, "schemes", "SCH-KA-0001")
    copy_synthetic(kb_dir, "sources", "SRC-KA-0001")
    with pytest.raises(ValueError, match="scheme SCH-KA-0001: unresolved reference"):
        validate_dataset(kb_dir, include_synthetic=True)


def test_include_synthetic_validates_synthetic_set_internally(kb_dir: Path) -> None:
    for kind, record_id in [
        ("schemes", "SCH-KA-0001"),
        ("sources", "SRC-KA-0001"),
        ("eligibility-rules", "RULE-KA-0001"),
        ("eligibility-rules", "RULE-KA-0002"),
        ("eligibility-rules", "RULE-KA-0003"),
    ]:
        copy_synthetic(kb_dir, kind, record_id)
    result = validate_dataset(kb_dir, include_synthetic=True)
    assert set(result.schemes) == {"SCH-KA-0001"}
    assert set(result.sources) == {"SRC-KA-0001"}
    assert len(result.rules) == 3


def test_duplicate_ids_across_production_and_synthetic_are_rejected(kb_dir: Path) -> None:
    populate_valid(kb_dir)
    for kind, record_id in [
        ("schemes", "SCH-KA-0001"),
        ("sources", "SRC-KA-0001"),
        ("eligibility-rules", "RULE-KA-0001"),
        ("eligibility-rules", "RULE-KA-0002"),
        ("eligibility-rules", "RULE-KA-0003"),
    ]:
        copy_synthetic(kb_dir, kind, record_id)
    with pytest.raises(ValueError, match="Duplicate scheme IDs across production and synthetic"):
        validate_dataset(kb_dir, include_synthetic=True)


def test_synthetic_set_cannot_resolve_source_from_production(kb_dir: Path) -> None:
    copy_fixture(kb_dir, "sources", "SRC-KA-0001")
    copy_synthetic(kb_dir, "schemes", "SCH-KA-0001")
    with pytest.raises(ValueError, match="scheme SCH-KA-0001: unresolved reference"):
        validate_dataset(kb_dir, include_synthetic=True)


def test_existing_validator_script_does_not_print_rejected_values(kb_dir: Path, monkeypatch, capsys) -> None:
    path = copy_fixture(kb_dir, "schemes", "SCH-KA-0001")
    record = read(path)
    record["unexpected"] = "sentinel-content"
    write(path, record)

    script_path = ROOT / "scripts" / "validate_knowledge_base.py"
    spec = importlib.util.spec_from_file_location("surakshasetu_validate_kb", script_path)
    assert spec is not None and spec.loader is not None
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    monkeypatch.setattr(script, "ROOT", kb_dir.parent)

    exit_code = script.run_cli()
    diagnostic = capsys.readouterr().err
    assert exit_code == 1
    assert "SCH-KA-0001.json" in diagnostic
    assert "/unexpected" in diagnostic
    assert "additionalProperties" in diagnostic
    assert "sentinel-content" not in diagnostic


def test_pydantic_custom_validator_diagnostic_is_redacted(kb_dir: Path) -> None:
    path = add_custom_pydantic_failure(kb_dir)
    with pytest.raises(ValueError) as error:
        validate_dataset(kb_dir)
    diagnostic = str(error.value)
    assert f"schemes/{path.name}" in diagnostic
    assert "/benefits/0" in diagnostic
    assert "Pydantic error 'value_error'" in diagnostic
    assert "currency must be a three-letter uppercase code" not in diagnostic
    assert "input_value" not in diagnostic
    assert "sentinel-content" not in diagnostic


def test_existing_validator_script_redacts_pydantic_custom_error(
    kb_dir: Path, monkeypatch, capsys
) -> None:
    path = add_custom_pydantic_failure(kb_dir)
    script_path = ROOT / "scripts" / "validate_knowledge_base.py"
    spec = importlib.util.spec_from_file_location("surakshasetu_validate_kb_pydantic", script_path)
    assert spec is not None and spec.loader is not None
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    monkeypatch.setattr(script, "ROOT", kb_dir.parent)

    exit_code = script.run_cli()
    captured = capsys.readouterr()
    output = captured.out + captured.err
    assert exit_code != 0
    assert f"schemes/{path.name}" in output
    assert "/benefits/0" in output
    assert "Pydantic error 'value_error'" in output
    assert "currency must be a three-letter uppercase code" not in output
    assert "input_value" not in output
    assert "sentinel-content" not in output
    assert "Traceback" not in output
