# SurakshaSetu Service Integration Contracts (v1)

> **Status:** Proposed integration contracts for independent teammate services. Main-application clients and gateways treat unconfigured services as unavailable.

## 1. AI Reasoning Service (Teammate 1)
- `GET /health` -> `{ "status": "ok" }`
- `POST /api/v1/explain`
  - **Request:**
    - `question: string` (required)
    - `scheme_id?: string | null`
    - `scheme_context?: object | null`
    - `eligibility_result?: object | null`
    - `retrieved_sources: RetrievedChunk[]`
  - **Response:**
    - `answer: string`
    - `citations: Citation[]` (`source_id`, `title`, `url`, `page_number?`, `verification_status`)
    - `limitations: string[]`
    - `model_metadata?: { model?: string, provider?: string } | null`
  - **Safety:** Explanatory text only; never an eligibility decision.

## 2. RAG Retrieval Service (Teammate 3)
- `GET /health` -> `{ "status": "ok" }`
- `POST /api/v1/retrieval/query`
  - **Request:** `query: string`, `scheme_id?: string | null`, `top_k?: int` (default 5)
  - **Response:** `chunks: RetrievedChunk[]` with `text`, `source_id`, `document_title`, `source_url`, `page_number?`, `verification_status`, `score?`.

## 3. Language Services (Teammate 2)
- `GET /health` -> `{ "status": "ok" }`
- `GET /api/v1/languages/capabilities` -> `{ "supported_languages": ["en", "hi", "kn"], "stt_available": bool, "translation_available": bool, "tts_available": bool }`
- `POST /api/v1/stt/transcribe` -> Multipart/base64 audio + `language` (`en` | `hi` | `kn`) + `consent_granted: true`. Returns `{ "transcript": string, "language": string, "requires_confirmation": true }`.
- `POST /api/v1/translate` -> `{ "text": string, "source_language": string, "target_language": string }`. Returns `{ "translated_text": string }`.
- `POST /api/v1/tts/synthesize` -> `{ "text": string, "language": string }`. Returns `{ "audio_base64": string, "content_type": string }`.
