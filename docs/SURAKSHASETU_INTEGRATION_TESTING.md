# SurakshaSetu Integration Testing

- **Backend:** `cd backend && PYTHONPATH=. .venv/bin/pytest tests/` — Uses `httpx.MockTransport` in `tests/test_service_integrations.py` so no live Ollama, FAISS, or paid voice APIs are required.
- **Frontend:** `cd frontend && npm test && npm run build` — Verifies existing beneficiary & governance tests and TypeScript compilation of `src/types/integrations.ts` and `src/services/api.ts`.
