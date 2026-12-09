# Testing Strategy

Use synthetic profiles and clearly labeled illustrative records unless a fixture has been researched and reviewed.

## Unit tests
Test eligibility operators, missing/unknown values, boundaries and effective dates; normalization, source freshness and review state; input/privacy validation, error normalization and citation checks; provider adapters with deterministic mocks.

## Integration and API
Test discovery, retrieval, eligibility, advisor and language contracts; migrations and repositories; timeouts, provider outages and malformed outputs; appropriate auth, rate limits, size limits and safe errors; compatibility across frontend/backend/AI/language services.

## AI evaluation
Maintain a versioned, human-reviewed set of questions and expected evidence. Measure retrieval recall, factual support, citation validity, abstention, eligibility explanation fidelity, prompt-injection resilience, and regression across providers. Plausibility alone is not correctness.

## Multilingual
Evaluate translation, ASR, and TTS separately by language/task. Include numerals, dates, names, scheme terms, code-switching, accents, noisy audio, and assistive technology. Record evaluation method and thresholds; model availability alone does not prove language coverage.

## UX and release evidence
Test keyboard use, screen readers, contrast, responsive layouts, low bandwidth, plain-language comprehension, and recovery from errors; include intended users before broad usability claims. PRs state checks run and results. Scheme fact changes need source/reviewer traceability; rule changes need positive, negative, boundary, and unknown cases.
