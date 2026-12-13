#!/usr/bin/env python3
"""Validate production and synthetic knowledge-base records and references."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

try:
    from app.services.knowledge_base_validation import validate_dataset
except ImportError as exc:
    if exc.name == "jsonschema":
        raise SystemExit(
            "Missing dependency: run 'python -m pip install -r backend/requirements-dev.txt'"
        ) from exc
    raise


def main() -> None:
    dataset = validate_dataset(ROOT / "knowledge-base", include_synthetic=True)
    groups = {
        (rule.scheme_id, rule.group_id)
        for rule in dataset.rules.values()
    }
    print(
        "Knowledge-base validation passed: "
        f"{len(dataset.schemes)} schemes, {len(dataset.sources)} sources, "
        f"{len(dataset.rules)} eligibility conditions; {len(groups)} groups checked."
    )
    print("Checked: JSON Schema Draft 2020-12, formats, Pydantic models, IDs,")
    print("         bidirectional cross-file references and group consistency.")
    print("Note: an empty eligibility_rule_ids list must evaluate to unknown.")
    print("Note: schema/integrity success does not authorize eligibility decisions.")


def run_cli() -> int:
    try:
        main()
        return 0
    except ValueError as exc:
        print(f"VALIDATION FAILED: {exc}", file=sys.stderr)
        return 1
    except KeyError:
        # A malformed record must not leak a key or value through exception repr.
        print("VALIDATION FAILED: record is missing required data", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(run_cli())
