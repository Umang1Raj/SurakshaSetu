# SurakshaSetu Knowledge Base

This directory stores structured, source-backed government scheme information for discovery and deterministic eligibility evaluation.

**JSON is the canonical storage format.** Schemas use JSON Schema Draft 2020-12. YAML is not a parallel source of truth.

A record passing schema validation is only structurally valid; it is not automatically factually correct, current, or approved for public use.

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
├── eligibility-rules/
└── examples/
    └── synthetic/
        ├── schemes/
        ├── sources/
        └── eligibility-rules/
```

Keep one record per JSON file. The filename must equal the record ID plus `.json`.

## Record responsibilities and identifiers

| Record | ID example | Responsibility |
|---|---|---|
| Scheme | `SCH-KA-0001` | Name, jurisdiction, categories, summary, benefits, documents, application steps, validity and linked IDs |
| Source | `SRC-KA-0001` | Official evidence URL, publisher, jurisdiction, dates, evidence location and review metadata |
| Eligibility condition | `RULE-KA-0001` | One atomic condition, its group, typed comparison and source provenance |

IDs are stable, uppercase identifiers using letters, digits, dots, underscores or hyphens. A rule references its parent scheme using `scheme_id`. Scheme records list their rule IDs and source IDs. All references must resolve to records in this knowledge base.

## Categories and documents

- Use `categories` (an array), not a single category. A scheme may belong to multiple supported categories.
- The category `rural_development` covers schemes whose primary purpose is rural livelihoods, rural infrastructure, village development or rural public services. Use another category as well when the scheme has a distinct sector focus, such as agriculture or housing.
- Every document entry has `requirement_type`: `required`, `conditional`, or `optional`.
- Conditional documents must explain the condition in `notes`; do not present them as universally required.

## Eligibility condition grouping

Each eligibility-rule JSON file represents one atomic condition.

- Conditions with the same `group_id` belong to the same group within a scheme.
- Every condition in a group must repeat the same `group_operator`.
- `all_of`: every condition in that group must pass.
- `any_of`: at least one condition in that group must pass.
- **All groups belonging to a scheme are combined using AND.**
- The old `mandatory` flag is removed. Group operators define the Boolean structure; there is no separate per-condition mandatory override.
- Unsupported or unrepresentable complex conditions must produce `unknown`; never approximate them or silently omit them. For `all_of`, a known failure makes the group false, otherwise unresolved conditions make it unknown. For `any_of`, a known pass makes the group true, otherwise unresolved conditions make it unknown. Scheme-level AND uses the same false-dominates-unknown rule.
- **A scheme with an empty `eligibility_rule_ids` list, or no loaded rule records, must always evaluate to `unknown`** with reason `no_eligibility_rules_defined`. An empty list must never be treated as vacuously eligible.
- Missing, ambiguous, malformed or unsupported applicant inputs produce `unknown`, not an assumed pass or fail.
- Return per-condition and per-group outcomes, rule versions and source IDs.

## Operator and value-type contract

Every rule declares `field_type`, the expected JSON type of the applicant field. The backend must validate the actual applicant value against this type **without implicit coercion**, then apply the operator below. Invalid operator/field_type/expected_value combinations must be rejected when records are loaded; invalid applicant values must not be evaluated as passing.

| Operator | Allowed `field_type` | `expected_value` semantics |
|---|---|---|
| `equals`, `not_equals` | `string`, `number`, `integer`, `boolean` | One scalar of exactly the declared type; strict equality/inequality |
| `greater_than`, `greater_than_or_equal`, `less_than`, `less_than_or_equal` | `number`, `integer` | Numeric threshold of the declared type |
| `in`, `not_in` | Scalar types only | Non-empty array of values of exactly the field type; membership / non-membership |
| `contains` | `string`, `string_array`, `number_array`, `integer_array` | For strings, expected string is a substring; for arrays, expected scalar is an item to find |
| `is_true` | `boolean` | Must be literal `true`; applicant field must be boolean |
| `is_false` | `boolean` | Must be literal `false`; applicant field must be boolean |

Null values, mixed-type arrays, string-to-number conversions, truthy/falsy coercion, and ordering of non-numeric values are not supported. A rule definition with an incompatible operator, field type or expected value is invalid and must be rejected by the backend rather than guessed.

## Evidence, review and freshness policy

1. Prefer implementing ministry/department guidelines, government orders, notifications and official scheme/application portals.
2. Directories can help discover schemes, but important facts must be checked against current material from the implementing authority.
3. Record source URL, publisher, jurisdiction, retrieval timestamp, last checked timestamp and the page, section, clause or table supporting the fact.
4. Keep official wording separate from reviewed translations. A translation must not change legal meaning, limits, amounts or dates.
5. Do not infer missing values or dates. Use null where the schema permits it and make the evaluator return unknown when evidence is insufficient.
6. Re-check time-sensitive details. Mark outdated or conflicting material accordingly.
7. When a scheme is marked `reviewed`, `last_verified_at` and `reviewed_by` must be present and valid.
8. When a rule is marked `reviewed`, `reviewed_at` and `reviewed_by` must be present and valid.
9. When a source is marked `verified`, `reviewed_at` and `reviewed_by` must be present and valid.

## Eligibility evaluation gate

**Eligibility evaluation requires a scheme record with `verification_status: reviewed`, every applicable rule record with `verification_status: reviewed`, and all supporting source records with `verification_status: verified` and current validity.** The evaluator must also check that the scheme/rules are effective on the requested evaluation date and that supporting sources have not expired, been superseded, or become conflicting/unavailable. If any gate fails, do not return an authoritative eligible/ineligible decision; return `unknown` with the reason and relevant source IDs.

A source's `last_checked_at` and effective dates are used by the backend's freshness policy; schema validation alone cannot determine whether a source is still current. The AI may translate or explain a result but must never change the deterministic outcome or invent a condition.

Every scheme's policy inventory is split into scheme-wide and BLC/AHP/ARH/ISS scopes. Legacy records without an inventory load as incomplete. A complete scope requires a reviewer attestation bound to its scope, version and criteria digest; the attester must be listed in server configuration `ELIGIBILITY_POLICY_REVIEWERS`. Mapped rules must also be reviewed by an authorized reviewer. Completeness means the full inventory was reviewed, not that all mandatory conditions were resolved. Unresolved mandatory criteria, missing or unapproved rule mappings, and missing review/source metadata block an authoritative assessment. Rules without a stored minimum-evidence setting default to `officially_verified`; non-self-declared evidence requires a rule-specific `fact_max_age_days`.

Only `mandatory_eligibility` criteria may map to eligibility rules. Preferences, project conditions and administrative processes remain in the policy inventory but are not evaluated as applicant eligibility; they require separate ranking, project or workflow handling. Until those separate evaluators exist, keep such criteria unresolved or mark them not applicable to applicant eligibility with an authorized rationale; they cannot be marked implemented as eligibility rules. `any_of` alternatives must belong to the same criterion and scope. Distinct mandatory criteria combine conjunctively, so a preference or another condition cannot satisfy a failed mandatory criterion.

## Cross-file validation

Run from the repository root:

```bash
python -m pip install -r backend/requirements-dev.txt
python scripts/validate_knowledge_base.py
```

The pinned development requirements include JSON Schema validation. The validator checks all three Draft 2020-12 schemas, each JSON record, filename/ID agreement, scheme-to-rule and scheme-to-source links, rule-to-scheme links in both directions, nested benefit/document/application-step source links, rule source links, and consistent operators within each group. It fails on dangling, missing, extra or mismatched cross-file references. Synthetic fixtures are structural/integrity tests only; they are deliberately unverified and must never be used to make real eligibility decisions.

## Review workflow

1. Discover a scheme, then locate the implementing authority's current official guidelines or notification.
2. Create source records and capture exact evidence locations.
3. Draft scheme and atomic eligibility-condition records using only supported facts.
4. Validate individual records and all cross-file references with the command above.
5. Have a second team member review authority, jurisdiction, dates, translations and rule interpretation.
6. Set source status to verified and scheme/rule status to reviewed only after the evidence review is complete; record who reviewed it and when.
7. Submit a focused pull request with official source links, validation output, tests and known gaps.

## Dates, privacy and repository hygiene

- Use ISO 8601 dates (`YYYY-MM-DD`) and timezone-aware ISO 8601 timestamps.
- Distinguish publication, effective, retrieval, last-checked and reviewed timestamps.
- Store scheme facts, not citizen profiles or application documents. Never commit Aadhaar numbers, phone numbers, addresses, bank details, credentials, API keys or other personal data.
- Use synthetic examples in tests. Do not add real scheme facts until they are checked against official sources.
- Prefer stable official URLs and precise evidence references over committing large downloaded documents.

## Current status

The schemas and synthetic fixtures define the proposed shared data contract. Synthetic records are intentionally unverified. No real scheme records are included or approved by these examples.
