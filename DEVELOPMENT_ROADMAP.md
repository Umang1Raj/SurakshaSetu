# Development Roadmap

Phases capture dependencies and evidence gates; they do not lock the team into a provider or model.

## Phase 0 — Foundations
Agree on a narrow first user journey and jurisdiction; establish privacy, contribution, and source-review practices; define shared scheme/source/rule/API schemas; create a synthetic evaluation set.
**Milestone:** reviewed architecture and contracts.

## Phase 1 — Trusted scheme data vertical slice
Research a small set of schemes from official portals and notifications. Record jurisdiction, source URL, effective/retrieval dates, and verification state. Normalize benefits, documents, and eligibility without guessing unknown values. Implement deterministic evaluation with eligible, ineligible, and unknown outcomes. Test boundaries and cite evidence.
**Dependency:** Research Developer and Project Lead agree on data model and review.
**Milestone:** users can inspect a reviewed record and understand a rule result.

## Phase 2 — Discovery and guidance API
Implement retrieval and filters over reviewed records, validation, stable errors, and source metadata. Build a minimal accessible frontend for discovery and detail views; keep preferences minimal and optional.
**Milestone:** one end-to-end flow works without AI-generated facts.

## Phase 3 — AI-assisted explanations
Add RAG grounded in curated records. Evaluate a hosted provider and optional local inference behind one interface. Add only bounded read tools. Require citations, abstention, and prompt-injection defenses; evaluate against reviewed examples.
**Dependency:** trusted data and retrieval API.
**Milestone:** AI improves explanation while deterministic checks stay authoritative.

## Phase 4 — Language support
Select initial languages based on user need and measured quality. Evaluate translation, ASR, and TTS separately, including names, numbers, dates, scheme terms, code-switching, and accessibility. Publish per-language coverage and limitations.
**Milestone:** selected journeys meet human-reviewed thresholds.

## Phase 5 — Voice and broader coverage
Evaluate consent, retention, latency, and device constraints for voice. Expand source-backed coverage. Add operational monitoring, abuse controls, accessibility review, and deployment plan.
**Milestone:** evidence-led expansion with operational support.

Across phases, include security, privacy, API compatibility, documentation, and fallback behavior. Paid infrastructure is not required for initial development; evaluate costs before later adoption.
