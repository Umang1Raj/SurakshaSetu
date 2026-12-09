# Database Design (Proposal)

Use normalized, versioned records. SQLite is a local-development proposal, not a deployment commitment. Plan migrations and stable identifiers before production data.

## Scheme
`id`, `name`, `description`, `category`, `jurisdiction_level`, normalized `jurisdiction_code`, structured `benefits`, official `application_url` and steps, status with evidence/dates, timestamps, and `record_version`. Amounts and status should only be populated when sourced.

## EligibilityCriterion
`id`, `scheme_id`, `field_key`, allowlisted `operator`, typed `expected_value`, `required`, `unknown_policy`, human-readable reason, supporting `source_id`/passage, effective dates, and review state. Never execute expressions supplied by users or documents.

## RequiredDocument
`id`, `scheme_id`, `name`, applicability/notes, `source_id`, effective dates, and review status.

## OfficialSource
`id`, `scheme_id`, publisher, title, URL, source type, retrieval/publication/effective dates, content hash or lawful excerpt reference, verification status, reviewer role, and review date. Prefer official portals, notifications, and department documents; secondary summaries are not authoritative eligibility evidence.

## SourceVerificationHistory
Append-only events with source ID, event type, old/new status, review time, reviewer role/internal account ID, and notes. Avoid personal data in notes.

## UserPreferences (optional)
If persistence is necessary, store explicit preferences such as language, broad categories, consent state, purpose, and retention metadata against a pseudonymous ID with deletion support. Do not persist income, health, caste, disability, identity documents, or household answers by default; prefer request-scoped data discarded after evaluation.

## Integrity
Link every criterion and fact-sensitive claim to evidence. Preserve unknown values; record effective dates/revisions; isolate user inputs from catalog data; prevent model output from directly changing records.
