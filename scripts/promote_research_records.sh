#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR/backend"

PYTHONPATH=. .venv/bin/python -m app.cli.promote_research \
  --source-db "sqlite:///$ROOT_DIR/backend/surakshasetu_researched.db" \
  --target-db "sqlite:///$ROOT_DIR/backend/surakshaSetu.db" \
  --backup-dir "$ROOT_DIR/backend/backups" \
  "$@"
