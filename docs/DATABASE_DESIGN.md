# Database Design

## Implemented persistence (integration baseline + Milestone A)

The original proposal below is retained as design context. The tables in this section describe the implemented SQLAlchemy metadata and migrations; future proposals are labelled separately.

| Table | Implemented purpose | Key integrity rules |
|---|---|---|
| `schemes` | Canonical scheme records and indexed discovery fields | Existing contract payload remains authoritative. |
| `sources` | Canonical evidence documents | Existing source payload remains authoritative. |
| `eligibility_rules` | Canonical eligibility rule records | Restrictive FK to `schemes`. |
| `jurisdictions` | Internal Central/State/UT identity and reviewed LGD reference | Unique external system/code pair; central has no external code. |
| `authorities` | Internal government body registry | Jurisdiction and parent FKs are restrictive; hierarchy cycles are rejected by the service. |
| `portals` | Internal official portal registry | Canonical URL unique; domain review and availability are separate state fields. |
| `portal_jurisdictions` | Intended portal jurisdiction scope | Composite key and restrictive FKs. |
| `portal_categories` | Intended portal category scope using the canonical category vocabulary | Composite key and database category check. |
| `research_tasks` | Internal research workflow and task outcome | Status/reason/completion checks; optional scope FKs to jurisdiction, portal, authority, and canonical source. |
| `coverage_assessments` | Historical findings for jurisdiction × category | Current row is selected explicitly, with a partial unique index per scope and a supersession link. |
| `registry_change_events` | Typed-target append-only operational audit | Exactly one typed FK target; SQLite triggers reject updates and deletes. |

Milestone A adds no HTTP routes. Registry writes are internal repository/service operations and use caller-owned SQLAlchemy transactions. Seed data is an explicit checked-in LGD reference snapshot, never downloaded at application startup. No real authorities, portals, research tasks, assessments or scheme coverage are seeded.

Task types identify portal, jurisdiction/category, authority, source, or follow-up research; source-review tasks reference the existing `sources` table rather than copying its evidence. Task status and completion outcome are separate from scheme verification. Assessments are a history, and one explicitly current assessment is retained per jurisdiction/category pair; `completed_no_candidates` records the bounded research result and does not establish that no schemes exist. No assessment row means not assessed.

Authority cycles are rejected by the hierarchy service and a SQLite recursive trigger. Registry mutations and their typed-target audit event must be written in the same caller-owned transaction; write errors must escape that transaction block. Audit actor identifiers are supplied by internal callers and are operational labels, not authenticated identities. Audit events have no update/delete repository operations and SQLite triggers enforce append-only behavior. There is no public registry API or authenticated admin surface in this milestone.

Jurisdiction source provenance is documented in [Registry Data Sources](REGISTRY_DATA_SOURCES.md).

## Future design proposal

Use normalized, versioned records. SQLite remains the current local persistence adapter; deployment database selection is a future decision. The sections below include future concepts and do not imply their implementation.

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
