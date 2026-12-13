# SurakshaSetu Backend

Minimal FastAPI foundation for the application API. The health endpoint has no
database or teammate-service dependency; future integrations should be added
behind the service/adaptor layer and keep the documented API contracts stable.

## Requirements

- Python 3.13 (tested with the Python version installed on your machine)
- `venv` and `pip`
- SQLite (bundled with the standard Python distribution)

## Local setup

Run these commands from `backend/`:

```bash
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
cp .env.example .env
```

The example environment file contains only non-secret defaults. Settings can
also be supplied directly as environment variables.

`DATABASE_URL` selects the SQLAlchemy database. The default configuration
points to `backend/surakshaSetu.db`; the example uses the same local SQLite
database when commands run from `backend/`. SQLite databases, journals and
write-ahead-log files are ignored by Git. Use a deployment-specific secret
manager and database URL outside local development; do not put credentials in
the example file.

`CORS_ALLOWED_ORIGINS` is a JSON array of exact HTTP(S) origins. The example
allows the two Vite development origins (`http://localhost:5173` and
`http://127.0.0.1:5173`). Add only trusted frontend origins for a deployment;
wildcard origins are rejected, and credentials are not enabled.

## Run the API

```bash
uvicorn app.main:app --reload
```

- Health: <http://127.0.0.1:8000/api/v1/health>
- Swagger UI: <http://127.0.0.1:8000/docs>
- ReDoc: <http://127.0.0.1:8000/redoc>

### Eligibility evaluation API

`POST /api/v1/schemes/{scheme_id}/eligibility/evaluate` requires a vertical and
fact envelope, for example `{"vertical":"blc","facts":{"age_years":
{"fact_id":"age_years","value":25}}}`. Client facts are always treated as
self-declared; attempts to send provenance, verification status or reviewer
identity are rejected. Legacy raw-dictionary bodies return 422 with
`unsupported_legacy_input`. A trusted server-side `applicant_fact_provider`
integration may enrich facts only after verifying independent evidence. No
provider is configured by default, so evidence-dependent rules return unknown.
Applicant data is evaluated in memory and is not persisted or returned.

The endpoint is disabled by default. It returns `503` unless
`ELIGIBILITY_API_ENABLED=true`, `ENVIRONMENT` is `development` or `test`, and
both policy settings below are configured:

```text
ELIGIBILITY_MAX_SOURCE_AGE_DAYS=30
ELIGIBILITY_MISSING_EFFECTIVE_DATE_POLICY=unknown
ELIGIBILITY_EVALUATION_TIMEZONE=Asia/Kolkata
ELIGIBILITY_POLICY_REVIEWERS=[]
```

Choose the maximum age and missing-date policy explicitly for each environment;
the application does not supply a freshness threshold. The API derives its
evaluation date and timestamp from one server-side UTC clock read. A successful
verification gate only permits deterministic rule aggregation; it does not
prove eligibility or replace an official decision. Responses include gate
issues and rule/source provenance, but not applicant or source-document data.
An `authoritative` assessment flag is true only when policy completeness,
review, source and evidence gates passed; it means reviewed configured criteria
were assessed and is not a government adjudication. Inventory attestations
bind each scope and version to the canonical criteria digest and a snapshot of
the reviewed criteria. The attesting reviewer ID must appear in
`ELIGIBILITY_POLICY_REVIEWERS`, a server-controlled JSON array. This allowlist
does not authenticate the human reviewer. Mapped rules must also be reviewed
by an authorized reviewer. Only `mandatory_eligibility` criteria map to
applicant eligibility rules. Preferences, project conditions and administrative
processes remain in the inventory for separate handling. `any_of` alternatives
must belong to one criterion and scope; distinct mandatory criteria combine
conjunctively. Absent legacy inventories load as incomplete, and absent rule
evidence requirements default to `officially_verified`. Non-self-declared facts
also require an explicit per-rule `fact_max_age_days`; otherwise they fail
closed.

The route uses existing database records only and performs reads without
persisting applicant data. CORS allows only configured origins and is not an
access-control mechanism. Authentication and rate limiting are required before
any public exposure; this milestone does not add either.

## Test

```bash
python -m pytest
```

Persistence tests use temporary SQLite files and do not access the local
development database.

## Persistence foundation

Three SQLAlchemy tables store the canonical records: `schemes`, `sources`, and
`eligibility_rules`. Each row has searchable metadata and a JSON `payload`
containing the complete validated Pydantic record. Repository reads rebuild
the original Pydantic model from that payload, retaining nested data, enum
values, nulls, dates and timezone offsets. Scheme categories are stored as a
JSON array and can be filtered. Eligibility rules have a restrictive foreign
key to their scheme; a scheme cannot be deleted while rules reference it.

Use `SchemeRepository`, `SourceRepository`, and `EligibilityRuleRepository`
from `app.db.repositories` for create/get/list/update/delete operations. Writes
flush within the caller's explicit SQLAlchemy transaction. Wrap related writes
in `with session.begin():` so a failure rolls back the full unit of work.
Repository write errors must escape the active transaction block. Do not catch
and suppress them inside the block; let SQLAlchemy roll back the entire unit
of work before handling the error outside it.
Duplicate IDs, missing scheme references, referenced-record deletion and
missing records raise safe domain exceptions from that module. Scheme lists
support category, jurisdiction (level, name or state/UT code), verification
status and pagination; page size is capped at 100. Rule lists can be scoped to
a scheme ID.

### Migrations

Run from `backend/` with the virtual environment active:

```bash
# Apply all migrations to a fresh local database
alembic upgrade head

# Show the current migration revision
alembic current

# Show available migration history
alembic history
```

The database is not created at Python import time. `alembic upgrade head` is
the explicit, reproducible initialization path. For later schema changes,
update the SQLAlchemy mappings, then create and review a migration:

```bash
alembic revision --autogenerate -m "describe the schema change"
alembic upgrade head
```

Review autogenerated migrations before applying them, especially when data
conversion or destructive changes are involved. To use a different local
SQLite file, set `DATABASE_URL`, for example:

```bash
DATABASE_URL=sqlite:////absolute/path/to/surakshaSetu.db alembic upgrade head
```

### Knowledge-base import

From `backend/` with the environment active, validate production records and
preview planned changes without writing:

```bash
python -m app.cli.import_knowledge_base
python -m app.cli.import_knowledge_base --dry-run
python -m app.cli.import_knowledge_base --dry-run --knowledge-base-dir /path/to/knowledge-base
```

The default mode is dry-run. It opens SQLite read-only, reports discovered and
validated counts plus planned creates, updates and unchanged records, and never
creates or migrates a database. To persist changes, explicitly use:

```bash
python -m app.cli.import_knowledge_base --apply
python -m app.cli.import_knowledge_base --apply --knowledge-base-dir /path/to/knowledge-base
```

Both modes require an existing SQLite database with all persistence tables at
the current Alembic head. Initialize or update it explicitly before importing:

```bash
alembic upgrade head
```

Apply validates the complete production dataset (synthetic examples are
excluded), checks the database revision and tables, then recalculates the plan
inside one transaction. It writes schemes, then sources, then eligibility
rules. If an operation fails, the transaction rolls back as a unit and the CLI
reports that no partial import was retained. Records missing from the source
directories are never deleted. An empty production dataset performs no writes.

Apply mode uses SQLite `BEGIN IMMEDIATE` when its SQLAlchemy transaction starts,
reserving SQLite's single-writer slot before reading records for the plan. A
concurrent writer waits for the configured SQLite busy timeout; if the timeout
expires, the import rolls back and asks you to retry. Dry-run remains a separate
read-only connection and does not acquire a write reservation.
