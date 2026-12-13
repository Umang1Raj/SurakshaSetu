# SurakshaSetu

An early-stage, AI-powered multilingual assistant to help people in India discover government benefits, understand eligibility, gather documents, and follow application guidance.

## Problem
Scheme information is spread across central and state portals, uses administrative language, and can be difficult to navigate across languages and literacy levels. SurakshaSetu aims to make it easier to find and understand that information while pointing users to authoritative sources.

## Goals
- Discover relevant central and state schemes across education, agriculture, employment, healthcare, pensions, women’s empowerment, housing, financial inclusion, entrepreneurship, and skills.
- Explain benefits, eligibility, required documents, and next steps in plain language.
- Personalize recommendations using only information needed for the task.
- Support a growing set of Indian languages, evaluating voice input/output separately.
- Cite official sources and mark incomplete or unverified information clearly.

This repository contains a working React + TypeScript frontend and FastAPI backend foundation, scheme discovery APIs, deterministic eligibility evaluation and verification gates, SQLite persistence, and internal nationwide research registry foundations. It does not yet contain a verified production scheme catalog. Nationwide research operations, administrative interfaces, and broader service integrations remain under development.

## Proposed technology direction
Implemented application foundation:
- Web: React, TypeScript, Vite.
- API: Python, FastAPI, HTTP/JSON.
- Local persistence: SQLite with SQLAlchemy and Alembic.

Planned, replaceable integrations:
- AI: provider-independent orchestration; Gemini API and optional local Qwen/Ollama experiments.
- Retrieval: source-backed retrieval; embeddings/vector search only where evaluation supports them.
- Language: evaluate IndicTrans2 for translation and IndicConformer/suitable Indic ASR and TTS candidates.
- Tests: pytest plus suitable frontend and accessibility tooling.

Keep local inference optional. Initial development must not require paid infrastructure.

## Architecture
The frontend calls a backend API. The backend coordinates deterministic eligibility checks, retrieval from a curated knowledge base, and optional AI reasoning. Translation, ASR, and TTS are separate replaceable services. Responses should include official source references and freshness metadata; AI must not invent scheme rules. See [System Architecture](docs/SYSTEM_ARCHITECTURE.md), [AI Architecture](docs/AI_ARCHITECTURE.md), and [API Contracts](docs/API_CONTRACTS.md).

## Team
| Role | Focus |
|---|---|
| Project Lead | Frontend, main backend, integration, orchestration, repository coordination |
| AI Developer | Reasoning, local LLM experiments, inference API |
| Language Developer | Translation, speech-to-text, text-to-speech |
| Research Developer | Official scheme research, eligibility rules, knowledge base |

The team uses a Mac, GPU laptops, and a separate research workstation. No exact hardware is assumed.

## Repository map
- `frontend/`: React + TypeScript + Vite discovery client
- `backend/`: FastAPI app, discovery/eligibility APIs, persistence, and internal registry services
- `ai-engine/reasoning/`: provider abstraction and reasoning experiments
- `language-services/`: translation, ASR, TTS boundaries
- `knowledge-base/`: canonical schemes, sources and eligibility rules; `reference/` contains reviewed jurisdiction reference data only
- `docs/`: project, API, data, language, AI, and testing design
- `tests/`: cross-component test plans and future tests
- `scripts/`: safe development utilities

## Getting started
1. Clone the private repository and check out `integration` for combined development.
2. Read [CONTRIBUTING.md](CONTRIBUTING.md), [DEVELOPMENT_ROADMAP.md](DEVELOPMENT_ROADMAP.md), and the architecture docs.
3. Follow the backend and frontend startup instructions in their respective READMEs.
4. Never add secrets, citizen personal data, model weights, or large datasets to Git.

## Status
**Application foundation in active development.** The repository includes a working frontend, FastAPI backend, discovery endpoints, deterministic eligibility infrastructure, and internal jurisdiction/registry foundations. There is no verified production scheme catalog yet. Nationwide scheme research operations and administrative interfaces are still under development. Scheme information must come from official government sources and remain appropriately unverified until reviewed; eligibility results are not authoritative government determinations.
