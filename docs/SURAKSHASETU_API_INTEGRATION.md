# SurakshaSetu API Integration

## Main Backend Integration Endpoints
- `GET /api/v1/integrations/status` — Reports `CONFIGURED_AND_HEALTHY`, `CONFIGURED_BUT_UNAVAILABLE`, or `NOT_CONFIGURED` for `ai_reasoning`, `rag`, and `language`.
- `POST /api/v1/assistant/query` — Orchestrates RAG retrieval + AI explanation, filters citations to retrieved `source_id`s, flags unverified sources, and sets `authoritative_eligibility_decision=false`.
- `GET /api/v1/languages/capabilities` — Proxies language capabilities.
- `POST /api/v1/languages/stt/transcribe` — Requires `consent_granted=true` and returns `requires_confirmation=true`.
- `POST /api/v1/languages/translate` & `POST /api/v1/languages/tts/synthesize` — Proxies translation and TTS.
