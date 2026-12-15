#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RESEARCH_DB="$ROOT_DIR/backend/surakshasetu_researched.db"
RESEARCH_DB_URL="sqlite:///$RESEARCH_DB"

echo "============================================================"
echo "RESEARCH PREVIEW — SurakshaSetu Research Mode"
echo "Active database: $RESEARCH_DB"
echo "ELIGIBILITY_API_ENABLED=false (fail-closed)"
echo "============================================================"

(
  cd "$ROOT_DIR/backend"
  DATABASE_URL="$RESEARCH_DB_URL" PYTHONPATH=. .venv/bin/alembic upgrade head
  DATABASE_URL="$RESEARCH_DB_URL" PYTHONPATH=. .venv/bin/python -m app.cli.research_catalogue \
    --database-url "$RESEARCH_DB_URL" \
    --research-dir "$ROOT_DIR/knowledge-base/research-pilot"
)

cleanup() {
  echo ""
  echo "Stopping SurakshaSetu research mode processes..."
  [[ -n "${BACKEND_PID:-}" ]] && kill "$BACKEND_PID" 2>/dev/null || true
  [[ -n "${FRONTEND_PID:-}" ]] && kill "$FRONTEND_PID" 2>/dev/null || true
}
trap cleanup INT TERM EXIT

(
  cd "$ROOT_DIR/backend"
  DATABASE_URL="$RESEARCH_DB_URL" \
  RESEARCH_MODE=true \
  ELIGIBILITY_API_ENABLED=false \
  PYTHONPATH=. .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
) &
BACKEND_PID=$!

(
  cd "$ROOT_DIR/frontend"
  npm run dev -- --host 127.0.0.1 --port 5173
) &
FRONTEND_PID=$!

echo "Research mode active: Frontend http://127.0.0.1:5173 | Backend http://127.0.0.1:8000"
wait
