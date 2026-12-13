"""Dry-run or explicitly apply production knowledge-base records."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from app.services.knowledge_base_importer import (
    ImportApplyError,
    ImportPlan,
    apply_import,
    build_import_plan,
    default_knowledge_base_dir,
)


def render_report(plan: ImportPlan) -> str:
    mode_line = (
        "Mode: DRY RUN — no database changes were made."
        if plan.dry_run
        else "Mode: APPLY — database transaction committed successfully."
    )
    lines = ["Knowledge Base Import", mode_line]
    if not any(plan.discovered.values()):
        lines.append("No production records to import. Existing database records were left untouched.")
    for kind, label in (
        ("schemes", "Schemes"),
        ("sources", "Sources"),
        ("eligibility_rules", "Eligibility rules"),
    ):
        counts = plan.counts(kind)
        action_noun = "would create" if plan.dry_run else "created"
        update_noun = "would update" if plan.dry_run else "updated"
        lines.append(
            f"{label}: discovered {plan.discovered[kind]}, validated {plan.validated[kind]}, "
            f"{action_noun} {counts['create']}, {update_noun} {counts['update']}, "
            f"unchanged {counts['unchanged']}"
        )
    create_label, update_label = (
        ("would create", "would update") if plan.dry_run else ("created", "updated")
    )
    lines.append(
        "Totals: "
        + ", ".join((
            f"{create_label} {sum(plan.counts(kind)['create'] for kind in plan.records)}",
            f"{update_label} {sum(plan.counts(kind)['update'] for kind in plan.records)}",
            f"unchanged {sum(plan.counts(kind)['unchanged'] for kind in plan.records)}",
        ))
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate, plan, or apply production knowledge-base records.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Plan changes without writing (the default).")
    mode.add_argument("--apply", action="store_true", help="Persist changes in one database transaction.")
    parser.add_argument(
        "--knowledge-base-dir", type=Path, default=default_knowledge_base_dir(),
        help="Knowledge-base root (defaults to the repository production knowledge-base).",
    )
    args = parser.parse_args(argv)
    try:
        plan = (
            apply_import(args.knowledge_base_dir)
            if args.apply
            else build_import_plan(args.knowledge_base_dir)
        )
        print(render_report(plan))
        return 0
    except ImportApplyError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except (ValueError, OSError) as exc:
        operation = "apply" if args.apply else "dry-run"
        # Validation diagnostics are redacted by the validation service; print
        # only their safe message, never an exception representation/traceback.
        print(f"Import {operation} failed: {exc}", file=sys.stderr)
        return 1
    except Exception:
        operation = "apply" if args.apply else "dry-run"
        print(f"Import {operation} failed: an unexpected error occurred.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
