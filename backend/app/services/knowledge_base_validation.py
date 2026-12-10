"""Reusable validation of canonical knowledge-base records and references."""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker
from pydantic import ValidationError

from app.schemas.knowledge_base import EligibilityRuleRecord, SchemeRecord, SourceRecord

RECORD_CONFIG = {
    "schemes": ("scheme_id", "scheme.schema.json", SchemeRecord),
    "sources": ("source_id", "source.schema.json", SourceRecord),
    "eligibility-rules": ("rule_id", "eligibility-rule.schema.json", EligibilityRuleRecord),
}


@dataclass(frozen=True)
class ValidatedDataset:
    """Validated Pydantic records and corresponding canonical JSON objects."""

    schemes: dict[str, SchemeRecord]
    sources: dict[str, SourceRecord]
    rules: dict[str, EligibilityRuleRecord]
    raw_schemes: dict[str, dict[str, Any]]
    raw_sources: dict[str, dict[str, Any]]
    raw_rules: dict[str, dict[str, Any]]


def discover_json_files(folder: Path) -> list[Path]:
    """Recursively find JSON files in deterministic relative-path order."""
    if not folder.exists():
        return []
    if not folder.is_dir():
        raise ValueError(f"{folder}: expected a directory")
    return sorted(folder.rglob("*.json"), key=lambda path: path.as_posix())


def load_json(path: Path) -> Any:
    """Decode one JSON file, reporting the path for I/O and syntax failures."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"{path}: invalid JSON at line {exc.lineno}, column {exc.colno}"
        ) from None
    except (OSError, UnicodeError):
        raise ValueError(f"{path}: JSON file is unreadable") from None


def _json_path(parts: Any) -> str:
    tokens = [str(part).replace("~", "~0").replace("/", "~1") for part in parts]
    return "/" + "/".join(tokens) if tokens else "/"


def _schema_diagnostic(error: Any) -> str:
    """Render a JSON path and keyword without including instance values."""
    path = list(error.path)
    keyword = str(error.validator or "schema")
    if keyword == "required" and isinstance(error.instance, dict):
        path.extend(name for name in error.validator_value if name not in error.instance)
    elif keyword == "additionalProperties" and isinstance(error.instance, dict):
        allowed = error.schema.get("properties", {})
        path.extend(name for name in error.instance if name not in allowed)
    return f"{_json_path(path)}: failed '{keyword}' constraint"


def _pydantic_diagnostics(error: ValidationError) -> str:
    """Report Pydantic error locations and codes without messages or input data."""
    entries = error.errors(include_input=False, include_context=False, include_url=False)
    if not entries:
        return "<root>: Pydantic validation failed"
    return "; ".join(
        f"{_json_path(entry['loc'])}: Pydantic error '{entry['type']}'"
        for entry in entries
    )


def load_records(folder: Path, schema_dir: Path, record_kind: str) -> dict[str, dict[str, Any]]:
    """Schema-validate records, enforcing IDs, filenames and per-kind uniqueness."""
    if record_kind not in RECORD_CONFIG:
        raise ValueError(f"unsupported record kind: {record_kind}")
    id_field, schema_name, _ = RECORD_CONFIG[record_kind]
    schema_path = schema_dir / schema_name
    schema = load_json(schema_path)
    try:
        Draft202012Validator.check_schema(schema)
    except Exception:
        raise ValueError(f"{schema_path}: invalid Draft 2020-12 schema") from None
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    records: dict[str, dict[str, Any]] = {}
    for path in discover_json_files(folder):
        record = load_json(path)
        if not isinstance(record, dict):
            raise ValueError(f"{path}: record must be a JSON object")
        errors = sorted(
            validator.iter_errors(record),
            key=lambda item: (list(item.path), str(item.validator)),
        )
        if errors:
            details = "; ".join(_schema_diagnostic(error) for error in errors)
            raise ValueError(f"{path}: JSON Schema validation failed: {details}") from None
        record_id = record[id_field]
        if path.stem != record_id:
            raise ValueError(f"{path}: filename does not match record ID field '{id_field}'")
        if record_id in records:
            raise ValueError(f"{path}: duplicate record ID in field '{id_field}'")
        records[record_id] = record
    return records


def require_refs(refs: list[str], known: dict[str, Any], context: str) -> None:
    for ref in refs:
        if ref not in known:
            raise ValueError(f"{context}: unresolved reference")


def merge_records(target: dict[str, Any], additions: dict[str, Any], label: str) -> None:
    duplicates = set(target).intersection(additions)
    if duplicates:
        raise ValueError(
            f"Duplicate {label} across production and synthetic records"
        )
    target.update(additions)


def value_matches(value: Any, field_type: str) -> bool:
    """Strict JSON type matching; bool is not an integer or number."""
    if field_type == "string":
        return isinstance(value, str)
    if field_type == "boolean":
        return isinstance(value, bool)
    if field_type == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if field_type == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return False


def validate_rule_operator_compatibility(rule_id: str, rule: dict[str, Any]) -> None:
    """Existing cross-record rule operator/type check, shared with script."""
    field_type, operator, expected = rule["field_type"], rule["operator"], rule["expected_value"]
    scalar_types = {"string", "number", "integer", "boolean"}
    if operator in {"equals", "not_equals"}:
        valid = field_type in scalar_types and value_matches(expected, field_type)
    elif operator in {"greater_than", "greater_than_or_equal", "less_than", "less_than_or_equal"}:
        valid = field_type in {"number", "integer"} and value_matches(expected, field_type)
    elif operator in {"in", "not_in"}:
        valid = (
            field_type in scalar_types and isinstance(expected, list) and bool(expected)
            and all(value_matches(item, field_type) for item in expected)
        )
    elif operator == "contains":
        item_type = field_type.removesuffix("_array") if field_type.endswith("_array") else None
        valid = value_matches(expected, "string") if field_type == "string" else (
            item_type in {"string", "number", "integer"} and value_matches(expected, item_type)
        )
    elif operator == "is_true":
        valid = field_type == "boolean" and expected is True
    elif operator == "is_false":
        valid = field_type == "boolean" and expected is False
    else:
        valid = False
    if not valid:
        raise ValueError(
            f"rule {rule_id}: incompatible operator, field_type and expected_value combination"
        )


def validate_relationships(
    schemes: dict[str, dict[str, Any]],
    sources: dict[str, dict[str, Any]],
    rules: dict[str, dict[str, Any]],
) -> None:
    """Apply existing cross-file integrity rules to exactly the provided set."""
    groups: dict[tuple[str, str], str] = {}
    for scheme_id, scheme in schemes.items():
        require_refs(scheme["source_ids"], sources, f"scheme {scheme_id}")
        for benefit in scheme["benefits"]:
            require_refs(benefit["source_ids"], sources, f"scheme {scheme_id} benefit")
        for document in scheme["required_documents"]:
            require_refs(document["source_ids"], sources, f"scheme {scheme_id} document")
        for step in scheme["application_steps"]:
            require_refs(step["source_ids"], sources, f"scheme {scheme_id} application step")
        require_refs(scheme["eligibility_rule_ids"], rules, f"scheme {scheme_id} rules")
        for rule_id in scheme["eligibility_rule_ids"]:
            if rules[rule_id]["scheme_id"] != scheme_id:
                raise ValueError(
                    f"scheme {scheme_id}: rule reference points to a different scheme"
                )
    for rule_id, rule in rules.items():
        parent_id = rule["scheme_id"]
        if parent_id not in schemes:
            raise ValueError(f"rule {rule_id}: unresolved parent scheme reference")
        if rule_id not in schemes[parent_id]["eligibility_rule_ids"]:
            raise ValueError(f"rule {rule_id}: parent scheme {parent_id} does not list this rule")
        require_refs(rule["source_ids"], sources, f"rule {rule_id}")
        validate_rule_operator_compatibility(rule_id, rule)
        group_key = (parent_id, rule["group_id"])
        previous = groups.get(group_key)
        if previous is not None and previous != rule["group_operator"]:
            raise ValueError(
                f"scheme {parent_id} group {rule['group_id']}: mixed group_operator values"
            )
        groups[group_key] = rule["group_operator"]
    for source_id, source in sources.items():
        require_refs(source.get("supersedes_source_ids", []), sources, f"source {source_id} supersedes")


def validate_dataset(
    knowledge_base_dir: Path,
    *,
    include_synthetic: bool = False,
) -> ValidatedDataset:
    """Validate production records and optionally validate fixtures separately."""
    knowledge_base_dir = knowledge_base_dir.resolve()
    schema_dir = knowledge_base_dir / "schemas"
    def load_set(root: Path) -> tuple[dict[str, dict[str, Any]], ...]:
        return (
            load_records(root / "schemes", schema_dir, "schemes"),
            load_records(root / "sources", schema_dir, "sources"),
            load_records(root / "eligibility-rules", schema_dir, "eligibility-rules"),
        )

    def validate_models(
        raw: dict[str, dict[str, Any]], kind: str, root: Path
    ) -> dict[str, Any]:
        model_type = RECORD_CONFIG[kind][2]
        records = {}
        for record_id, value in raw.items():
            try:
                records[record_id] = model_type.model_validate(value)
            except ValidationError as exc:
                folder = kind
                path = next(
                    (candidate for candidate in discover_json_files(root / folder)
                     if candidate.stem == record_id),
                    root / folder / f"{record_id}.json",
                )
                raise ValueError(
                    f"{path.relative_to(knowledge_base_dir)}: Pydantic validation failed: "
                    f"{_pydantic_diagnostics(exc)}"
                ) from None
        return records

    production_root = knowledge_base_dir
    production_raw = load_set(production_root)
    validate_relationships(*production_raw)
    production_models = tuple(
        validate_models(raw, kind, production_root)
        for raw, kind in zip(production_raw, RECORD_CONFIG)
    )
    raw_sets = [production_raw]
    model_sets = [production_models]

    synthetic_root = knowledge_base_dir / "examples" / "synthetic"
    if include_synthetic and synthetic_root.exists():
        synthetic_raw = load_set(synthetic_root)
        validate_relationships(*synthetic_raw)
        synthetic_models = tuple(
            validate_models(raw, kind, synthetic_root)
            for raw, kind in zip(synthetic_raw, RECORD_CONFIG)
        )
        for production, synthetic, label in zip(
            production_raw, synthetic_raw, ("scheme IDs", "source IDs", "rule IDs")
        ):
            if duplicates := set(production).intersection(synthetic):
                raise ValueError(
                    f"Duplicate {label} across production and synthetic records"
                )
        raw_sets.append(synthetic_raw)
        model_sets.append(synthetic_models)

    combined_raw = tuple(
        {key: value for dataset in raw_sets for key, value in dataset[index].items()}
        for index in range(3)
    )
    combined_models = tuple(
        {key: value for dataset in model_sets for key, value in dataset[index].items()}
        for index in range(3)
    )
    return ValidatedDataset(
        schemes=combined_models[0], sources=combined_models[1], rules=combined_models[2],
        raw_schemes=combined_raw[0], raw_sources=combined_raw[1], raw_rules=combined_raw[2],
    )
