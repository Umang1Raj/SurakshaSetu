# SurakshaSetu Knowledge Base

This directory stores structured, source-backed government scheme information. It is the curated evidence layer used by discovery, deterministic eligibility evaluation, and later retrieval-augmented explanations.

**Important:** A record passing JSON Schema validation is structurally valid; it is not automatically factually correct or approved for public use.

## Directory layout

```text
knowledge-base/
├── README.md
├── schemas/
│   ├── scheme.schema.json
│   ├── source.schema.json
│   └── eligibility-rule.schema.json
├── schemes/
├── sources/
└── eligibility-rules/
```

## Record responsibilities

| Record | Responsibility |
|---|---|
| Scheme | Public-facing scheme identity, jurisdiction, summary, benefits, documents, application steps, and references |
| Source | Provenance for official documents and portals, including dates and evidence locations |
| Eligibility rule | One versioned, deterministic criterion linked to a scheme and its supporting evidence |

Use the JSON Schemas in `schemas/` as the structural contract. Keep one record per JSON file and use stable IDs in filenames, for example `SCHEME-EXAMPLE-001.json`, `SRC-EXAMPLE-001.json`, and `RULE-EXAMPLE-001.json`.

## Evidence and verification policy

1. Prefer the implementing ministry or department's official guidelines, government orders, notifications, and official scheme/application portals.
2. National or state scheme directories can help discover schemes, but verify important facts against the implementing authority's current official material.
3. Record the exact source URL, publisher, jurisdiction, retrieval timestamp, and the page, section, clause, or table supporting each extracted fact.
4. Do not infer missing values. Use an explicit unknown/unspecified state in application logic; do not manufacture a value to satisfy a required field.
5. A scheme must not be marked `reviewed` until its key facts and linked sources have been checked by a reviewer.
6. Re-check time-sensitive details such as application windows, benefit amounts, income limits, and document lists. Mark records `needs_update`, `superseded`, or `conflicting` when appropriate.
7. Keep the original official wording available. Translations are display aids and should be reviewed; they must not silently change conditions, amounts, dates, or legal meaning.

## Identifier and linking conventions

- IDs are stable, uppercase identifiers using letters, digits, dots, underscores, or hyphens.
- Every ID referenced by another record must resolve to an existing record.
- A scheme's `source_ids` list contains sources supporting the record as a whole.
- Benefit, document, and application-step entries also carry their own `source_ids` so individual claims can be traced.
- Each eligibility rule references its parent `scheme_id` and at least one supporting `source_id`.
- Do not reuse an ID for a different scheme, source, or rule.

## Eligibility evaluation contract

The JSON Schema describes rule data; it does not execute the rule. The backend must implement and test the evaluator.

- Evaluate only rules with reviewed status and dates valid for the requested evaluation date.
- Validate applicant input types and allowed values before comparing.
- Missing, ambiguous, malformed, or unsupported inputs produce `unknown`, not a guessed pass or fail.
- A verified failed mandatory criterion produces an `ineligible` result.
- Return `eligible` only when every applicable mandatory criterion is verified and satisfied.
- Return per-criterion outcomes, explanations, rule versions, and source IDs.
- AI may translate or explain the result, but must never change the evaluator's outcome or invent a criterion.

The API contract uses three outcomes: `eligible`, `ineligible`, and `unknown`.

## Dates and timestamps

- Use ISO 8601 dates (`YYYY-MM-DD`) for publication/effective dates.
- Use ISO 8601 timestamps with a timezone for retrieval and review timestamps, for example `2026-12-10T10:00:00+05:30`.
- Distinguish publication date, effective date, retrieval date, and last verification date. They are not interchangeable.
- If an official source does not state a date, keep it null rather than estimating it.

## Review workflow

1. Discover a scheme from an official government directory or department portal.
2. Locate the implementing authority's current guidelines or notification.
3. Create source records and capture evidence locations.
4. Draft the scheme record and eligibility rules using only supported facts.
5. Validate JSON against the schemas and check all cross-record IDs.
6. Have another team member review source authority, jurisdiction, effective dates, translations, and rule interpretation.
7. Update verification statuses only after review; record review date and reviewer.
8. Submit a focused pull request with source links, test evidence, known gaps, and the changes made.

## Privacy and repository hygiene

- Store scheme facts, not real citizen profiles or application documents.
- Do not commit Aadhaar numbers, phone numbers, addresses, bank details, credentials, API keys, or other personal data.
- Use synthetic examples in tests and documentation.
- Do not store downloaded government PDFs or large datasets unless the team has explicitly reviewed licensing, size, and repository policy. Prefer stable official URLs and precise evidence references.

## Current status

The schemas define the initial proposed data contract. No scheme records are verified merely by the presence of these schemas. The team should review this contract before bulk data entry or implementation of the eligibility evaluator.
