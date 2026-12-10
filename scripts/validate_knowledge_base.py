#!/usr/bin/env python3
"""Validate SurakshaSetu knowledge-base JSON schemas and cross-file references."""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

try:
    from jsonschema import Draft202012Validator, FormatChecker
except ImportError:
    raise SystemExit("Missing dependency: run 'python -m pip install jsonschema'")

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
        raise ValueError(f"Duplicate {label} across production and synthetic records: {sorted(duplicates)}")
    target.update(additions)


def main():
    schemes = load_records(KB / "schemes", "scheme_id", "scheme.schema.json")
    sources = load_records(KB / "sources", "source_id", "source.schema.json")
    rules = load_records(
        KB / "eligibility-rules", "rule_id", "eligibility-rule.schema.json"
    )

    # Synthetic fixtures are validated against the exact same schemas and
    # cross-reference rules, but remain separate from production records.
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
        if rule["scheme_id"] not in schemes:
            raise ValueError(f"rule {rule_id}: missing scheme {rule['scheme_id']}")
        require_refs(rule["source_ids"], sources, f"rule {rule_id}")
        group_key = (rule["scheme_id"], rule["group_id"])
        previous = groups[group_key].get("operator")
        if previous is not None and previous != rule["group_operator"]:
            raise ValueError(
                f"scheme {rule['scheme_id']} group {rule['group_id']}: "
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

    # Reviewed/verified status is a runtime eligibility gate, not a fixture
    # requirement: unverified synthetic examples are expected to validate.
    print(
        "Knowledge-base validation passed: "
        f"{len(schemes)} schemes, {len(sources)} sources, "
        f"{len(rules)} eligibility conditions; "
        f"{len(groups)} groups checked."
    )
    print("Note: schema/integrity success does not authorize eligibility decisions.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError) as exc:
        print(f"VALIDATION FAILED: {exc}", file=sys.stderr)
        raise SystemExit(1)
