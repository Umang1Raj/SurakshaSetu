# SurakshaSetu — Consolidated UX Redesign, Scheme Information & Database Governance Report

**Date:** 2026-12-15  
**Branch:** `feature/product-functionality-and-ui-repair`  
**Status:** Verified in both Normal and Research modes; all research-pilot records remain `unverified` with `eligibility_rule_ids: []` and `ELIGIBILITY_API_ENABLED=false`.

## 1. Homepage & Header Changes
- **Header (`frontend/src/components/layout/Header.tsx`)**: Removed redundant `Search schemes` link; retained `Explore schemes` (`/explore`), `How it works` (`/#how-it-works`), `About us` (`/#about`), Language selector, Backend connection status, and `Get started` (scrolls/focuses `#homepage-search`).
- **Homepage (`frontend/src/App.tsx`)**: Content order is now: (1) Header + Research Preview banner, (2) Breadcrumb (`Home`) + Hero (`Search schemes` scrolls/focuses `#benefit-search`, `Explore schemes` -> `/explore`), (3) Search Schemes (`#homepage-search`), (4) Search results (`#results`, rendered only after user submission and removed on `Clear all`), (5) Explore by Category (`#categories`), (6) `How SurakshaSetu helps` (`#how-it-works`), (7) `About Us` (`#about`), (8) Language selector, Tools & Footer.

## 2. Search Behaviour & Result Placement
- Homepage search executes without requiring category selection and renders results immediately below `SearchPanel` and above `Explore by Category`.
- `SearchPanel` provides a dedicated `Search` submit button and a separate `Explore` button navigating to `/explore` without submitting a search query.
- Verified search phrases (`backend/app/services/scheme_search.py`): `gas connection` / `cooking gas` -> `SCH-IN-PMUY-0001`; `free bus travel` / `women's bus travel` -> `SCH-KA-SHAKTI-0001`; `ration` / `food grains` -> `SCH-KA-ANNA-BHAGYA-0001`; `health insurance` / `hospital expenses` -> `SCH-IN-ABPMJAY-0001`; unrelated queries (`quantum rocket`) -> `[]`.

## 3. Explore Navigation & Category Pages
- `/explore` renders the general Explore landing page with jurisdiction pills (`All schemes`, `Central (India)`, `Karnataka (KA)`), category cards with live backend counts, and all available schemes.
- Clicking any category card navigates to `/explore/:categoryKey` (e.g., `/explore/healthcare`, `/explore/foodSecurity`, `/explore/education`), displaying category title, description, matching count, `Back to Explore`, `Back to main site`, and honest empty states when 0 records exist.
- Search state and Explore state remain isolated in `App.tsx`; browsing `/explore/healthcare` does not overwrite homepage or `/search` queries.

## 4. How It Works, About Us & Redesigned Informational Section
- Replaced the placeholder section with **How SurakshaSetu helps** (`#how-it-works`) featuring four steps: `01 — Discover`, `02 — Understand`, `03 — Verify`, `04 — Take the next step`.
- Added a dedicated `#about` section (`Built for transparent public-benefit discovery`) stating that SurakshaSetu does not approve applications, guarantee eligibility, or apply on a citizen's behalf.
- Added `scroll-margin-top: 84px` and hash-anchor navigation from any route (`/explore`, `/search`, `/schemes/:id`) back to `/#how-it-works` and `/#about`.

## 5. Improved Scheme Descriptions & Evidence Sources
- Enriched `knowledge-base/research-pilot/` with primary official portal sources (`SRC-IN-ABPMJAY-NHA-2026` at `https://nha.gov.in/PM-JAY`, `SRC-KA-AHARA-PORTAL-2026` at `https://ahara.karnataka.gov.in/`) and source-backed benefits, required documents, application steps, and portal URLs across all 4 schemes (`SCH-IN-PMUY-0001`, `SCH-IN-ABPMJAY-0001`, `SCH-KA-ANNA-BHAGYA-0001`, `SCH-KA-SHAKTI-0001`).
- Unavailable details explicitly display `"Not yet confirmed from the available official sources."`, and sources distinguish `Primary policy document` vs `Official summary / portal`.

## 6. Category Taxonomy & Schema Changes
- Added distinct `FOOD_SECURITY = "food_security"` and `PENSION = "pension"` values to `Category` in `backend/app/schemas/knowledge_base/scheme.py`, updated `SchemeSearchRequest.categories` `max_length=15` in `backend/app/schemas/scheme_discovery.py`, and updated frontend `SchemeCategory`, `api.ts`, `CategoryGrid.tsx`, and `SchemeResults.tsx`.
- `SchemeORM.categories` is stored as JSON without a SQL enum constraint, so no destructive table migration was required. `SCH-KA-ANNA-BHAGYA-0001` is now classified under `["food_security"]`.

## 7. Database Governance & Safe Promotion Workflow
- **Normal Mode (`./scripts/run_normal.sh`)**: Uses `backend/surakshaSetu.db` (SHA-256 `311d03ed76bbdb4f60ef3c4f1449d693c599921d50c36716decc135c9e361ed7`, unchanged), `research_mode: false`, `0` research records.
- **Research Mode (`./scripts/run_researched.sh`)**: Uses `backend/surakshasetu_researched.db` (`6` sources + `4` schemes = `10` records, all `unverified`, `eligibility_rule_ids: []`, `ELIGIBILITY_API_ENABLED=false`).
- **Controlled Promotion (`backend/app/cli/promote_research.py`, `scripts/promote_research_records.sh`)**:
  - Dry-run by default (`--dry-run`); refuses unverified schemes/sources/rules, incomplete `policy_inventory`, or missing active `PolicyAttestationORM`.
  - On `--apply` (when all preflight checks pass): takes a consistent `sqlite3.Connection.backup()` snapshot in `backend/backups/` (git-ignored), runs `PRAGMA integrity_check`, writes a SHA-256 audit manifest, and promotes inside a single transaction.
  - Provides `--restore-from-backup` (requiring `--force` if target is newer).

## 8. Verification & Test Results
- **Backend**: `cd backend && PYTHONPATH=. .venv/bin/pytest tests/` — **447 passed, 0 failed** (including `test_promote_research.py`, `test_research_catalogue.py`, and `test_scheme_search.py`); `pip check` passed.
- **Frontend**: `cd frontend && npm test` — **59 passed, 0 failed** across 4 test files (`App.test.tsx`, `i18n.test.tsx`, `AssistantPanel.test.tsx`, `MvpPanels.test.tsx`); `npm run build` passed.
- **`git diff --check`**: exit code `0`.
- **Browser Verification**: Verified live Normal Mode (`research_mode: false`, `items: []`) and Research Mode (`research_mode: true`, all 4 schemes, `/explore/foodSecurity`, `/schemes/SCH-IN-ABPMJAY-0001`, `#how-it-works`, mobile `390px`) in headless Brave Browser.

## 9. Remaining Limitations
- All four research-pilot schemes remain `unverified` with `eligibility_rule_ids: []` and `ELIGIBILITY_API_ENABLED=false` pending human review of primary MoPNG, MoHFW/NHA, and Karnataka Government Orders.
- Formal `PolicyAttestationORM` promotion was verified on disposable test databases in `test_promote_research.py`; the live promotion CLI correctly refuses to promote the unverified research-pilot schemes.
