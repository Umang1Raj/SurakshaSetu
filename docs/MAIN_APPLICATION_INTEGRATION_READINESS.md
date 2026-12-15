# SurakshaSetu — Main Application Integration Readiness Audit

**Date:** 2026-12-14
**Workspace:** `/Users/aryan/Projects/SurakshaSetu` (branch `feature/product-functionality-and-ui-repair`)

## 1. Executive Summary

The core SurakshaSetu main application (React + Vite frontend, FastAPI + SQLAlchemy backend, deterministic eligibility engine, policy-review governance, and 5-language UI localization) is implemented and passes all unit/integration tests. Integration with the three independent teammate services (AI Reasoning, RAG Retrieval, and Language/Voice Services) is prepared via typed HTTP clients, gateway routes, and status diagnostics, and fails closed until those external services and runtime secrets are configured.

## 2. Architecture Overview

- **Frontend (`frontend/src/`):** React 19 + TypeScript + Vite + Tailwind + `i18next` (`en`, `kn`, `hi`, `ta`, `te`). Covers scheme discovery (`SearchPanel`, `CategoryGrid`, `SchemeResults`), scheme details (`SchemeDetails`), deterministic preliminary eligibility (`EligibilityPanel`), AI assistant (`AssistantPanel`, `IntegrationStatusBadge`), and admin governance (`AdminGovernancePanel`).
- **Backend (`backend/app/`):** FastAPI + SQLAlchemy + Alembic (`0001`–`0006`). Enforces policy inventory completeness, typed applicant fact envelopes, evidence provenance/freshness, OIDC/JWT reviewer auth, and async `httpx` integration clients.

## 3. Registered API Endpoint Inventory (24 OpenAPI operations)

- `GET /api/v1/health`
- `POST /api/v1/schemes/search`
- `GET /api/v1/schemes/{scheme_id}`
- `POST /api/v1/schemes/{scheme_id}/eligibility/evaluate`
- `GET /api/v1/integrations/status`
- `POST /api/v1/assistant/query`
- `GET /api/v1/languages/capabilities`
- `POST /api/v1/languages/stt/transcribe`
- `POST /api/v1/languages/translate`
- `POST /api/v1/languages/tts/synthesize`
- `GET/POST /api/v1/admin/policy-review/*` (14 governance, readiness, attestation, coverage-approval, town-notification, and audit-event endpoints)

## 4. Feature Status

- **Complete:** Scheme discovery & details, deterministic eligibility gate & aggregator, OIDC/JWT reviewer governance & audit log, geographic coverage approval & town notification intake, 5-language static UI localization (`en`, `kn`, `hi`, `ta`, `te`), and backend integration gateway/clients.
- **Blocked on Teammates / External Config:**
  1. **Teammate 1 (AI Reasoning / Ollama / Qwen3):** `AI_REASONING_SERVICE_URL` (`GET /health`, `POST /api/v1/explain`).
  2. **Teammate 2 (Language Services / IndicTrans2 / Gnani Prisma / TTS):** `LANGUAGE_SERVICE_URL` (`GET /health`, `GET /api/v1/languages/capabilities`, `POST /api/v1/stt/transcribe`, `POST /api/v1/translate`, `POST /api/v1/tts/synthesize`) and dynamic scheme content translation.
  3. **Teammate 3 (RAG / FAISS):** `RAG_SERVICE_URL` (`GET /health`, `POST /api/v1/retrieval/query`).
  4. **Production OIDC & PMAY-U 2.0 Policy Verification:** Real OIDC IDP configuration and MoHUA/State-UT clarifications.

## 5. Root Cause of Known Scheme Discovery Blocker

Inspection of default runtime settings (`app.core.config.get_settings()`) showed:
- `cursor_secret_set=False` (`SCHEME_SEARCH_CURSOR_SECRET` unset in default `.env`) -> `POST /api/v1/schemes/search` fails closed with **HTTP 503** (`"Scheme discovery is temporarily unavailable"`).
- `elig_enabled=False` (`ELIGIBILITY_API_ENABLED` defaults to `false`) -> `POST /api/v1/schemes/{scheme_id}/eligibility/evaluate` fails closed with **HTTP 503**.
- Default `surakshaSetu.db` has no seeded schemes unless migrations + importer are run against a configured database.
- Frontend `VITE_API_BASE_URL` defaults cleanly when `frontend/.env` is absent, and `SchemeSearchRequest` matches `POST /api/v1/schemes/search` (`query`, `limit`, `filters`, `cursor`).

## 6. Test Verification

- **Frontend (`cd frontend && npm test`):** **49 passed, 0 failed** across 4 test files (`App.test.tsx`, `i18n.test.tsx`, `MvpPanels.test.tsx`, `AssistantPanel.test.tsx`).
- **Backend (`cd backend && PYTHONPATH=. .venv/bin/pytest tests/`):** **443 passed, 0 failed** (verified on this branch).

## 7. Prioritized Integration Plan

1. Configure `SCHEME_SEARCH_CURSOR_SECRET`, `ELIGIBILITY_API_ENABLED`, and OIDC IDP settings in deployment environments.
2. Connect Teammate 3 (`RAG_SERVICE_URL`) and Teammate 1 (`AI_REASONING_SERVICE_URL`), then run end-to-end `/api/v1/assistant/query` citation-grounding tests.
3. Connect Teammate 2 (`LANGUAGE_SERVICE_URL`) for dynamic scheme translation and consent-gated STT/TTS.
4. Complete human policy review & attestation for PMAY-U 2.0 (`SCH-IN-PMAYU2-0001`) before enabling authoritative public guidance.
