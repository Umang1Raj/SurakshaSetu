# System Architecture

## Components
- **Frontend:** implemented React/TypeScript/Vite client for scheme discovery and details. It does not own authoritative eligibility rules.
- **Backend API:** implemented Python/FastAPI service for catalog search/details and gated deterministic eligibility evaluation over stable HTTP/JSON contracts.
- **AI reasoning:** replaceable orchestration for evidence-grounded question interpretation and explanation; not the source of scheme truth.
- **Language services:** independent adapters for translation, ASR, and TTS.
- **Knowledge base:** versioned structured schemes, eligibility rules, official sources, and verification history.
- **Database:** SQLite with SQLAlchemy/Alembic persistence for the canonical knowledge base and internal research registry; deployment database selection remains open.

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
## Implemented registry foundation

The backend now has an internal, non-HTTP registry for canonical Central/State/UT reference jurisdictions, government authorities, official portals, portal scope mappings, research tasks, coverage assessments, and append-only change events. It complements the existing canonical scheme/source/rule store and does not duplicate those facts. The checked-in jurisdiction references are reviewable and explicitly seeded; application startup does not fetch data. No admin authentication or registry API is implemented, so these services are not exposed as public operations. Registry audit actor IDs are operator-supplied labels, not authenticated identity claims. See [Registry Data Sources](REGISTRY_DATA_SOURCES.md) and [Database Design](DATABASE_DESIGN.md).

Nationwide research coordination, public administrative APIs, portal monitoring, scraping, scheme candidate intake, and coverage reporting remain planned work. Registry scope declarations and completed research tasks are not proof of verified portal ownership, verified scheme facts, or exhaustive scheme coverage.
