# Frontend–Backend Integration

## API Endpoints Connected
- `GET /api/v1/health` — Backend connection status indicator in `Header` / `Footer`.
- `POST /api/v1/schemes/search` — Scheme discovery search & pagination (`searchSchemes`).
- `GET /api/v1/schemes/{scheme_id}` — Scheme details & eligibility criteria (`fetchSchemeDetails`).
- `POST /api/v1/schemes/{scheme_id}/eligibility/evaluate` — Preliminary eligibility evaluation (`evaluateSchemeEligibility`).
- `GET /api/v1/policy-review/sources`, `GET /api/v1/policy-review/geography-versions`, `GET /api/v1/policy-review/audit-events` — Administrative governance dashboard (`fetchAdminGovernanceSnapshot`), protected by OIDC/JWT bearer token held in memory only.

## Build & Test
- Frontend unit & component tests: `cd frontend && npm test` (38 passed).
- Production TypeScript & Vite build: `cd frontend && npm run build`.
- Backend API & service tests: `cd backend && PYTHONPATH=. .venv/bin/pytest tests/` (436 passed).
