#!/usr/bin/env python3
"""Validate SurakshaSetu knowledge-base schemas and cross-file references."""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

try:
    from jsonschema import Draft202012Validator, FormatChecker
except ImportError:
    raise SystemExit(
        "Missing dependency: run 'python -m pip install -r backend/requirements-dev.txt'"
    )

ROOT = Path(__file__).resolve().parents[1]
KB = ROOT / "knowledge-base"
SCHEMA_DIR = KB / "schemas"


def load_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"{path.relative_to(ROOT)}: {exc}") from exc


def load_records(folder: Path, id_field: str, schema_name: str):
    schema = load_json(SCHEMA_DIR / schema_name)
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    records = {}
    if not folder.exists():
        return records
    for path in sorted(folder.rglob("*.json")):
        record = load_json(path)
        errors = sorted(validator.iter_errors(record), key=lambda e: list(e.path))
        if errors:
            details = "; ".join(
                f"{'/'.join(map(str, error.path)) or '<root>'}: {error.message}"
                for error in errors
            )
            raise ValueError(f"{path.relative_to(ROOT)}: {details}")
        record_id = record[id_field]
        if path.stem != record_id:
            raise ValueError(
                f"{path.relative_to(ROOT)}: filename must be {record_id}.json"
            )
        if record_id in records:
            raise ValueError(f"Duplicate {id_field}: {record_id}")
        records[record_id] = record
    return records


def require_refs(refs, known, context):
    for ref in refs:
        if ref not in known:
            raise ValueError(f"{context}: unresolved reference {ref}")


def merge_records(target, additions, label):
    duplicates = set(target).intersection(additions)
    if duplicates:
        raise ValueError(
            f"Duplicate {label} across production and synthetic records: "
            f"{sorted(duplicates)}"
        )
    target.update(additions)


def value_matches(value, field_type):
    """Strict JSON-type check; bool is deliberately not treated as an integer."""
    if field_type == "string":
        return isinstance(value, str)
    if field_type == "boolean":
        return isinstance(value, bool)
    if field_type == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if field_type == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return False


def validate_rule_operator_compatibility(rule_id, rule):
    """Fail fast on operator/value combinations not allowed by the data contract."""
    field_type = rule["field_type"]
    operator = rule["operator"]
    expected = rule["expected_value"]
    scalar_types = {"string", "number", "integer", "boolean"}

    if operator in {"equals", "not_equals"}:
        valid = field_type in scalar_types and value_matches(expected, field_type)
    elif operator in {
        "greater_than",
        "greater_than_or_equal",
        "less_than",
        "less_than_or_equal",
    }:
        valid = (
            field_type in {"number", "integer"}
            and value_matches(expected, field_type)
        )
    elif operator in {"in", "not_in"}:
        valid = (
            field_type in scalar_types
            and isinstance(expected, list)
            and len(expected) > 0
            and all(value_matches(item, field_type) for item in expected)
        )
    elif operator == "contains":
        if field_type == "string":
            valid = isinstance(expected, str)
        elif field_type.endswith("_array"):
            item_type = field_type.removesuffix("_array")
            valid = item_type in {"string", "number", "integer"} and value_matches(
                expected, item_type
            )
        else:
            valid = False
    elif operator == "is_true":
        valid = field_type == "boolean" and expected is True
    elif operator == "is_false":
        valid = field_type == "boolean" and expected is False
    else:
        valid = False

    if not valid:
        raise ValueError(
            f"rule {rule_id}: incompatible operator/field_type/expected_value "
            f"combination ({operator}, {field_type}, {expected!r})"
        )


def main():
    schemes = load_records(KB / "schemes", "scheme_id", "scheme.schema.json")
    sources = load_records(KB / "sources", "source_id", "source.schema.json")
    rules = load_records(
        KB / "eligibility-rules", "rule_id", "eligibility-rule.schema.json"
    )

    # Synthetic fixtures are validated against the same schemas and integrity
    # rules, but remain separate from production data.
    examples = KB / "examples" / "synthetic"
    if examples.exists():
        merge_records(
            schemes,
            load_records(examples / "schemes", "scheme_id", "scheme.schema.json"),
            "scheme IDs",
        )
        merge_records(
            sources,
            load_records(examples / "sources", "source_id", "source.schema.json"),
            "source IDs",
        )
        merge_records(
            rules,
            load_records(
                examples / "eligibility-rules",
                "rule_id",
                "eligibility-rule.schema.json",
            ),
            "rule IDs",
        )

    groups = defaultdict(dict)
    for scheme_id, scheme in schemes.items():
        require_refs(scheme["source_ids"], sources, f"scheme {scheme_id}")
        for benefit in scheme["benefits"]:
            require_refs(benefit["source_ids"], sources, f"scheme {scheme_id} benefit")
        for document in scheme["required_documents"]:
            require_refs(document["source_ids"], sources, f"scheme {scheme_id} document")
        for step in scheme["application_steps"]:
            require_refs(step["source_ids"], sources, f"scheme {scheme_id} application step")

        # Forward references: every ID declared by a scheme must resolve to a
        # rule whose parent scheme is exactly this scheme.
        require_refs(
            scheme["eligibility_rule_ids"], rules, f"scheme {scheme_id} rules"
        )
        for rule_id in scheme["eligibility_rule_ids"]:
            if rules[rule_id]["scheme_id"] != scheme_id:
                raise ValueError(
                    f"scheme {scheme_id}: rule {rule_id} points to "
                    f"{rules[rule_id]['scheme_id']}"
                )

    for rule_id, rule in rules.items():
        parent_scheme_id = rule["scheme_id"]
        if parent_scheme_id not in schemes:
            raise ValueError(f"rule {rule_id}: missing scheme {parent_scheme_id}")

        # Reverse reference: a rule file must also be listed by its parent
        # scheme. This catches orphaned rule files that forward checks miss.
        if rule_id not in schemes[parent_scheme_id]["eligibility_rule_ids"]:
            raise ValueError(
                f"rule {rule_id}: parent scheme {parent_scheme_id} does not list "
                "this rule in eligibility_rule_ids"
            )

        require_refs(rule["source_ids"], sources, f"rule {rule_id}")
        validate_rule_operator_compatibility(rule_id, rule)

        group_key = (parent_scheme_id, rule["group_id"])
        previous = groups[group_key].get("operator")
        if previous is not None and previous != rule["group_operator"]:
            raise ValueError(
                f"scheme {parent_scheme_id} group {rule['group_id']}: "
                f"mixed group_operator values {previous!r} and "
                f"{rule['group_operator']!r}"
            )
        groups[group_key]["operator"] = rule["group_operator"]

    for source_id, source in sources.items():
        require_refs(
            source.get("supersedes_source_ids", []),
            sources,
            f"source {source_id} supersedes",
        )

    print(
        "Knowledge-base validation passed: "
        f"{len(schemes)} schemes, {len(sources)} sources, "
        f"{len(rules)} eligibility conditions; "
        f"{len(groups)} groups checked."
    )
    print("Checked: JSON Schema Draft 2020-12, formats, typed operators, IDs,")
    print("         bidirectional cross-file references and group consistency.")
    print("Note: an empty eligibility_rule_ids list must evaluate to unknown.")
    print("Note: schema/integrity success does not authorize eligibility decisions.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError) as exc:
        print(f"VALIDATION FAILED: {exc}", file=sys.stderr)
        raise SystemExit(1)
