# GitHub Actions Backend CI

## Overview
The backend CI workflow ([backend-ci.yml](file:///Users/aryan/Projects/SurakshaSetu/.github/workflows/backend-ci.yml)) runs automated tests on `ubuntu-latest` with `contents: read` least-privilege permissions and concurrency cancellation for superseded PR runs.

## Triggers
- `pull_request` targeting `integration`
- `push` to `feature/pmay-u2-policy-review`
- `workflow_dispatch` (manual trigger)

## Python Environment & Dependencies
- **Python**: `3.13` via `actions/setup-python@v5` with pip caching keyed on `backend/requirements*.txt`.
- **Dependencies**: Installs `backend/requirements-dev.txt` (which includes `backend/requirements.txt` and `alembic==1.20.1`), followed by `pip check`.

## Automated Test Execution
Runs `cd backend && PYTHONPATH=. pytest tests/` using isolated temporary SQLite databases (`tmp_path`), ephemeral local signing keys for OIDC tests, and no `.env` files, live OIDC tenants, or external government APIs.

## Inspecting Failed Runs & Future PRs
- Open the **Actions** tab in GitHub (or the **Checks** tab on the PR) and select the `Backend Test Suite` job to view step logs.
- Any future pull request targeting `integration` will automatically trigger `Backend CI`.
