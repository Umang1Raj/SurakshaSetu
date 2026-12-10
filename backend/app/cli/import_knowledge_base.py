"""Read-only dry-run planning for production knowledge-base records."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from app.services.knowledge_base_importer import ImportPlan, build_import_plan, default_knowledge_base_dir


def render_report(plan: ImportPlan) -> str:
    lines = ["Knowledge Base Import Plan", "Mode: DRY RUN — no database changes were made."]
    if not any(plan.discovered.values()):
        lines.append("No production records to import. Existing database records were left untouched.")
    for kind, label in (
        ("schemes", "Schemes"),
        ("sources", "Sources"),
        ("eligibility_rules", "Eligibility rules"),
    ):
        counts = plan.counts(kind)
        lines.append(
            f"{label}: discovered {plan.discovered[kind]}, validated {plan.validated[kind]}, "
            f"create {counts['create']}, update {counts['update']}, unchanged {counts['unchanged']}"
        )
    lines.append(
        "Totals: "
        + ", ".join(
            f"{action} {sum(plan.counts(kind)[action] for kind in plan.records)}"
            for action in ("create", "update", "unchanged")
        )
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Plan knowledge-base changes without writing to SQLite.")
    parser.add_argument("--dry-run", action="store_true", help="Explicitly select the only supported mode.")
    parser.add_argument(
        "--knowledge-base-dir", type=Path, default=default_knowledge_base_dir(),
        help="Knowledge-base root (defaults to the repository production knowledge-base).",
    )
    args = parser.parse_args(argv)
    try:
        print(render_report(build_import_plan(args.knowledge_base_dir)))
        return 0
    except (ValueError, OSError) as exc:
        print(f"Import dry-run failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
