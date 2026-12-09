# API Contracts (Proposal)

Examples are design contracts, not deployed endpoints. Use JSON over HTTP and version routes (e.g. `/api/v1`). Stable errors may look like `{"error":{"code":"invalid_request","message":"...","request_id":"..."}}`; never include stack traces or sensitive values.

## Scheme discovery — `POST /api/v1/schemes/search`
Request:
```json
{"query":"support for a student","jurisdiction":{"state":"Karnataka"},"categories":["education"],"language":"en","limit":10}
```
Response:
```json
{"items":[{"scheme_id":"example-id","name":"Illustrative record","jurisdiction":{"level":"state","name":"Karnataka"},"summary":"Catalog summary","verification_status":"unverified","sources":[{"source_id":"src-1","title":"Official source","url":"https://example.gov.in/","retrieved_at":"2026-01-01"}]}],"next_cursor":null}
```
Examples are illustrative, not scheme facts.

## Eligibility — `POST /api/v1/eligibility/check`
Request: `{"scheme_id":"example-id","answers":{"age_years":19,"state":"Karnataka"},"language":"en"}`
Response:
```json
{"scheme_id":"example-id","outcome":"unknown","criteria":[{"criterion_id":"residency","outcome":"unknown","reason":"Required evidence has not been provided","source_ids":["src-1"]}],"disclaimer":"Guidance only; confirm with the official source."}
```
Outcomes: eligible, ineligible, unknown. Missing or unverifiable input is never coerced to pass/fail.

## AI benefits advisor — `POST /api/v1/advisor/ask`
Request: `{"question":"What documents should I prepare?","scheme_id":"example-id","language":"en","context":{}}`
Response: `{"answer":"The reviewed record lists the following. Confirm on the official portal.","citations":[{"source_id":"src-1","url":"https://example.gov.in/","title":"Official source"}],"confidence":"limited","follow_up_questions":[]}`
Ground answers in retrieved records and abstain when evidence is absent.

## Translation — `POST /api/v1/language/translate`
Request: `{"text":"Check the official source before applying.","source_language":"en","target_language":"hi"}`
Response: `{"translated_text":"...","source_language":"en","target_language":"hi","provider":"configured-adapter","quality_status":"machine_generated"}`
Preserve numbers, dates, names, conditions, and citations.

## Speech-to-text — `POST /api/v1/language/speech-to-text`
Request: multipart audio with optional `language` hint and `format`; obtain consent and enforce duration/size limits.
Response: `{"transcript":"recognized words","language":"hi","quality_status":"needs_confirmation","audio_retained":false}`
Users can correct transcripts.

## Text-to-speech — `POST /api/v1/language/text-to-speech`
Request: `{"text":"Your result is unknown until a detail is confirmed.","language":"hi","voice":"default"}`
Response: `{"audio_url":"/api/v1/audio/temporary-id","language":"hi","expires_at":"2026-01-01T00:00:00Z"}`
Audio is short-lived and not retained by default.

## Scheme retrieval — `GET /api/v1/schemes/{scheme_id}`
Response: `{"scheme_id":"example-id","name":"Illustrative record","benefits":[],"eligibility":[],"required_documents":[],"application_steps":[],"verification_status":"unverified","sources":[],"last_reviewed_at":null}`
Return provenance and verification state with fact-dependent responses.
