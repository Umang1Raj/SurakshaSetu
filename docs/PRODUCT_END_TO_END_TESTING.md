# Product End-to-End Testing

## Test Coverage
- **Frontend (`frontend/src/App.test.tsx`, `frontend/src/components/MvpPanels.test.tsx`)**:
  - 38 tests passing via `vitest run`: scheme search, category filtering, pagination, scheme details, `EligibilityPanel` preliminary `UNKNOWN` rendering, and `AdminGovernancePanel` snapshot loading.
  - TypeScript & Vite production build verified via `npm run build`.
- **Backend (`backend/tests/`)**:
  - 436 tests passing via `pytest tests/`, including `tests/test_functional_mvp_governance.py` covering `assess_scheme_readiness`, `decide_geographic_coverage`, and `ingest_town_notifications`.
