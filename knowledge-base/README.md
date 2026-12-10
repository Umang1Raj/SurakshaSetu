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
│   └── SCH-KA-0001.json
├── sources/
│   └── SRC-KA-0001.json
├── eligibility-rules/
│   └── RULE-KA-0001.json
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
| Eligibility condition | `RULE-KA-0001` | One atomic condition, its group, comparison and source provenance |

IDs are stable, uppercase identifiers using letters, digits, dots, underscores or hyphens. A rule references its parent scheme using `scheme_id`. Scheme records list their rule IDs and source IDs. All references must resolve to records in this knowledge base.

## Scheme categories and documents

- Use `categories` (an array), not a single category. A scheme may belong to multiple supported categories.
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
- `evaluation_support` is either `supported` or `unsupported`. Unsupported or unrepresentable complex conditions must produce `unknown`; never approximate them or silently omit them. If a group has an unsupported condition, apply three-valued logic conservatively: for `all_of`, a known failure makes the group false, otherwise unresolved conditions make it unknown; for `any_of`, a known pass makes the group true, otherwise unresolved conditions make it unknown. The scheme-level AND uses the same false-dominates-unknown rule.
- Missing, ambiguous, malformed or unsupported applicant inputs produce `unknown`, not an assumed pass or fail.
- Return per-condition and per-group outcomes, rule versions and source IDs.

## Evidence and verification policy

1. Prefer implementing ministry/department guidelines, government orders, notifications and official scheme/application portals.
2. Directories can help discover schemes, but important facts must be checked against current material from the implementing authority.
3. Record source URL, publisher, jurisdiction, retrieval timestamp, last checked timestamp and the page, section, clause or table supporting the fact.
4. Keep official wording separate from reviewed translations. A translation must not change legal meaning, limits, amounts or dates.
5. Do not infer missing values or dates. Use null where the schema permits it and make the evaluator return unknown when evidence is insufficient.
6. Re-check time-sensitive details. Mark outdated or conflicting material accordingly.

## Eligibility evaluation gate

**Eligibility evaluation requires a scheme record with `verification_status: reviewed`, every applicable rule record with `verification_status: reviewed`, and all supporting source records with `verification_status: verified` and current validity.** The evaluator must also check that the scheme/rules are effective on the requested evaluation date and that supporting sources have not expired, been superseded, or become conflicting/unavailable. If any gate fails, do not return an authoritative eligible/ineligible decision; return `unknown` with the reason and relevant source IDs.

A source marked verified must have non-null `reviewed_at` and `reviewed_by`. The source's `last_checked_at` and effective dates are used by the backend's freshness policy; schema validation alone cannot determine whether a source is still current.

The JSON Schema describes data, not execution. The backend must implement and test the grouped evaluator. AI may translate or explain a result but must never change the deterministic outcome or invent a condition.

## Cross-file validation

Run from the repository root:

```bash
python -m pip install jsonschema
python scripts/validate_knowledge_base.py
```

The validator checks all three Draft 2020-12 schemas, each JSON record, filename/ID agreement, scheme-to-rule and scheme-to-source links, rule-to-scheme links, nested benefit/document/application-step source links, rule source links, and consistent operators within each group. It fails on dangling references or mismatched group operators. The synthetic fixtures are structural/integrity tests only; they are deliberately unverified and must never be used to make real eligibility decisions.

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

The schemas and synthetic fixtures define the proposed shared data contract. Synthetic records are intentionally unverified. No real scheme facts are included or approved by these examples.
