# API Contracts

Use JSON over HTTP and version routes (e.g. `/api/v1`). Stable errors have the form `{"error":{"code":"invalid_request","message":"...","request_id":"..."}}`; never include stack traces or sensitive values.

## Scheme search — `POST /api/v1/schemes/search`

The request is a strict JSON object. All properties are optional; defaults are `language: "en"` and `limit: 10`.

```json
{"query":"student support","jurisdiction":{"level":"state","name":"Karnataka","state_or_ut_code":"KA"},"categories":["education","skill_development"],"language":"en","limit":10,"cursor":null}
```

- `query`: optional trimmed substring, at most 200 characters. Matching is case-insensitive across scheme name, official name, and summary for SQLite's supported text behavior. This is lexical substring search; it does not use semantic search, embeddings, or an LLM. SQLite's built-in `lower()` performs ASCII case conversion only unless SQLite is built with the ICU extension; this API does not provide full Unicode case folding.
- `jurisdiction`: optional object. Any supplied fields are combined with AND; accepted keys are canonical `level` (`central`, `state`, `union_territory`), `name`, and `state_or_ut_code`. At least one field is required when the object is present.
- `categories`: optional unique array of canonical category values. A scheme matches when it has **any** requested category.
- `language`: optional language tag. `name` uses the exact matching scheme translation when present, otherwise the canonical name.
- `limit`: integer from 1 through 50.
- `cursor`: opaque URL-safe Base64 cursor from a previous response. Its canonical JSON envelope contains a payload (`version`, `after`, `filters`, `language`, `limit`) and an HMAC-SHA256 signature over that complete payload. The filter fingerprint covers the normalized query, jurisdiction, categories, language, and page size. Cursors are signed for integrity, not encrypted; do not put confidential data in them. Reuse with changed search fields or page size is rejected with HTTP 400. The anchor is a `scheme_id`; pagination uses a `scheme_id` keyset, not an offset.

Configure `SCHEME_SEARCH_CURSOR_SECRET` as a stable, randomly generated secret of at least 32 bytes. Use the same value across workers and restarts. It has no default; search returns a sanitized HTTP 503 until configured.

Response:

```json
{"items":[{"scheme_id":"SCH-KA-0001","name":"Localized or canonical scheme name","official_name":null,"jurisdiction":{"level":"state","name":"Karnataka","state_or_ut_code":"KA"},"categories":["education"],"summary":"Catalog summary","verification_status":"reviewed","sources":[{"source_id":"SRC-KA-0001","title":"Official source title","url":"https://example.gov.in/scheme","verification_status":"verified"}],"missing_source_ids":[]}],"next_cursor":null}
```

`items` is empty when no records match. Items and source references are ordered deterministically. Missing source references are listed, never fabricated. Source verification status is preserved, including unverified and conflicting sources. Search returns only concise references; use the details endpoint for complete provenance.

## Scheme details — `GET /api/v1/schemes/{scheme_id}`

Returns the stored scheme identity and public content, nested benefits, required documents and application steps, eligibility criteria explicitly referenced by the scheme, validity and verification metadata, plus all available referenced sources. `missing_rule_ids` and `missing_source_ids` explicitly list references with no matching rule for this scheme or no source record. Unreferenced rule rows and rules associated with another scheme are not returned as criteria. A missing scheme returns HTTP 404.

Eligibility criteria include the rule and criterion IDs, description, applicant field and type, operator and expected value, unit, evaluation support, verification status, effective dates, and source IDs. Source details include title, URL, publisher, source type, jurisdiction, publication/effective dates, retrieval/check timestamps, language, evidence location, and verification status. Reviewer identities, reviewer notes, source review notes, and internal account identifiers are not returned.

```json
{
  "scheme_id":"SCH-KA-0001",
  "name":"Canonical scheme name",
  "official_name":null,
  "jurisdiction":{"level":"state","name":"Karnataka","state_or_ut_code":"KA"},
  "categories":["education"],
  "summary":"Catalog summary",
  "benefits":[],
  "eligibility_criteria":[],
  "missing_rule_ids":[],
  "required_documents":[],
  "application_steps":[],
  "official_portal_url":null,
  "validity":{"effective_from":null,"effective_until":null,"last_application_date":null},
  "verification_status":"unverified",
  "last_verified_at":null,
  "sources":[],
  "missing_source_ids":[]
}
```

## Eligibility evaluation — `POST /api/v1/schemes/{scheme_id}/eligibility/evaluate`

Request shape: `{"vertical":"blc","facts":{"age_years":{"fact_id":"age_years","value":25}}}`. Vertical must be `blc`, `ahp`, `arh`, or `iss`. Each fact has a matching map key and `fact_id`; client input may contain only the value. Client-supplied provenance, verification status and verifier identity are rejected. Legacy raw-dictionary request bodies return 422 with `unsupported_legacy_input`.

The server treats submitted values as self-declared. A trusted server-side applicant-fact provider may enrich them only after independent verification; no provider is enabled by default. Rules require a minimum evidence level and, for supported/official evidence, an explicit rule-specific maximum age. Missing, malformed, unverified, insufficient or stale evidence returns `unknown`.

Only `mandatory_eligibility` criteria map to applicant eligibility rules. Preferences, project conditions and administrative processes remain in the inventory for separate handling and cannot satisfy or fail applicant eligibility. `any_of` rules must belong to one criterion and scope; distinct mandatory criteria combine conjunctively. Only the gate can report `authoritative: true`, after validating the scheme-wide and selected-vertical inventory attestations, mandatory-criterion disposition, rule mappings, record reviews, supporting sources and fact evidence. Attestations bind scope, inventory version and canonical criteria digest, and the attester must be configured in `ELIGIBILITY_POLICY_REVIEWERS`. This indicates an assessment against reviewed configured criteria; it does not represent a government decision. Rule and aggregation service results are computational and non-authoritative.

The following contracts are planned interfaces, not deployed endpoints.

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
