# Beneficiary AI Assistant Guide

## Overview
The Beneficiary AI Assistant (`AssistantPanel.tsx`) provides a source-grounded, explanatory interface for government schemes and preliminary eligibility results via `POST /api/v1/assistant/query`.

## Integration & Status
- **Diagnostic Status (`IntegrationStatusBadge.tsx`):** Calls `GET /api/v1/integrations/status` to display whether AI Reasoning, RAG Retrieval, and Language Services are `Healthy`, `Unavailable`, or `Not configured`.
- **Non-blocking:** Optional service unavailability never blocks deterministic scheme search or eligibility evaluation.

## Safety & Source Verification
- **Explanatory Only:** AI responses never calculate or override `PASS`, `FAIL`, `UNKNOWN`, or `authoritative` eligibility statuses.
- **Citation Grounding:** Only citations matching retrieved `source_id`s are displayed, with explicit `verified` / `unverified` badges and limitation notices.
- **Honest Unavailable State:** When RAG or AI is unavailable, no fabricated answers are shown.
