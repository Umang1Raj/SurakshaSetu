# System Architecture

## Components
- **Frontend:** proposed React/TypeScript/Vite client for discovery, scheme details, minimal consent-aware inputs, citations, and accessible errors. It does not own authoritative eligibility rules.
- **Backend API:** proposed Python/FastAPI service for validation, privacy controls, catalog retrieval, deterministic checks, and stable HTTP/JSON contracts.
- **AI reasoning:** replaceable orchestration for evidence-grounded question interpretation and explanation; not the source of scheme truth.
- **Language services:** independent adapters for translation, ASR, and TTS.
- **Knowledge base:** versioned structured schemes, eligibility rules, official sources, and verification history.
- **Database:** SQLite proposed for a local prototype; keep persistence behind interfaces for later evaluation.

## Request flow
The client submits bounded JSON and selected language. The API validates and minimizes data. Discovery queries the catalog; eligibility invokes a deterministic evaluator. For explanations, the orchestrator retrieves relevant records/passages and calls a configured provider. Responses include reasons, source references, and freshness/review metadata. Optional language adapters transform presentation while preserving facts and citations.

## Development-machine coordination
The Project Lead's Mac coordinates frontend/backend integration. AI and Language Developers may expose experimental inference and language APIs from GPU laptops; the Research Developer curates records on a separate workstation. Document HTTP/JSON contracts, use trusted interfaces, and do not expose development services publicly by default. Services must be replaceable so a missing machine does not block basic discovery. No exact hardware is assumed.

## Errors and fallback
- Catalog/API unavailable: show retryable failure; do not imply no schemes exist.
- AI unavailable, rate-limited, or malformed: return source-backed facts and deterministic results without generated explanation.
- Evidence missing/stale/conflicting: abstain, show dates/uncertainty, and direct to official source or review.
- Translation unavailable/low confidence: retain source-language text and label it.
- ASR/TTS unavailable: keep text interaction.
- Invalid input: return a field-specific error without echoing sensitive input.

## Trust boundaries
Browser, external provider, local inference, official pages, and user text are distinct trust zones. Minimize transferred data, use authenticated transport where needed, and treat retrieved text and model output as untrusted.
