# SurakshaSetu — Pre-AI Development Git Checkpoint Readiness Report

**Date:** 2026-12-15  
**Repository:** `/Users/aryan/Projects/SurakshaSetu`  
**Current Branch:** `feature/product-functionality-and-ui-repair`  
**Base / HEAD Commit:** `d80daf81d6d0d6ed4445dc3ac1ec0e75dad9f0db` (`d80daf8` — `feat: add beneficiary AI assistant frontend (#23)`, aligned with `origin/integration`)  
**Status:** Read-only audit complete. No files have been staged, committed, or pushed.

---

## 1. Git Working Tree Summary

- **Tracked modifications:** 29 files (`3143 insertions(+), 596 deletions(-)`).
- **Staged files:** None.
- **`git diff --check`:** Passed (exit code `0`, no whitespace/conflict-marker errors).

---

## 2. Complete File Inventory (Classified into 9 Categories)

### 2.1 Application Implementation (Safe for Feature Commits)

**Tracked & Modified (24 files):**
- `.gitignore` (excludes backup/audit artifacts as configured)
- `backend/app/api/routes/health.py`
- `backend/app/core/config.py`
- `backend/app/db/repositories.py`
- `backend/app/schemas/knowledge_base/scheme.py`
- `backend/app/schemas/scheme_discovery.py`
- `frontend/package.json`
- `frontend/package-lock.json`
- `frontend/src/App.tsx`
- `frontend/src/components/admin/AdminGovernancePanel.tsx`
- `frontend/src/components/assistant/AssistantPanel.tsx`
- `frontend/src/components/assistant/IntegrationStatusBadge.tsx`
- `frontend/src/components/categories/CategoryGrid.tsx`
- `frontend/src/components/common/BackendStatus.tsx`
- `frontend/src/components/eligibility/EligibilityPanel.tsx`
- `frontend/src/components/layout/Footer.tsx`
- `frontend/src/components/layout/Header.tsx`
- `frontend/src/components/schemes/SchemeDetails.tsx`
- `frontend/src/components/schemes/SchemeResults.tsx`
- `frontend/src/components/search/SearchPanel.tsx`
- `frontend/src/hooks/useBackendHealth.ts`
- `frontend/src/main.tsx`
- `frontend/src/services/api.ts`
- `frontend/src/styles/index.css`
- `frontend/src/types/health.ts`
- `frontend/src/types/schemes.ts`

*(Note: 26 tracked files above minus 0 = 26; plus 3 modified test files in 2.2 = 29 tracked modified files total.)*

**Untracked & New (15 files):**
- `backend/app/cli/promote_research.py`
- `backend/app/cli/research_catalogue.py`
- `backend/app/services/scheme_search.py`
- `frontend/src/components/common/Breadcrumb.tsx`
- `frontend/src/i18n/index.ts`
- `frontend/src/i18n/locales/en.json`
- `frontend/src/i18n/locales/hi.json`
- `frontend/src/i18n/locales/kn.json`
- `frontend/src/i18n/locales/ta.json`
- `frontend/src/i18n/locales/te.json`
- `frontend/src/utils/routing.ts`
- `scripts/promote_research_records.sh`
- `scripts/run_normal.sh`
- `scripts/run_researched.sh`

*(14 untracked implementation/script files above.)*

### 2.2 Automated Tests (Safe for Feature Commits)

**Tracked & Modified (3 files):**
- `frontend/src/App.test.tsx`
- `frontend/src/components/AssistantPanel.test.tsx`
- `frontend/src/components/MvpPanels.test.tsx`

**Untracked & New (4 files):**
- `backend/tests/test_promote_research.py`
- `backend/tests/test_research_catalogue.py`
- `backend/tests/test_scheme_search.py`
- `frontend/src/i18n.test.tsx`

### 2.3 Documentation (Safe for Feature Commits)

**Untracked & New (3 milestone docs + this report):**
- `docs/CONSOLIDATED_PRODUCT_REDESIGN_AND_DATA_GOVERNANCE_REPORT.md`
- `docs/MAIN_APPLICATION_INTEGRATION_READINESS.md`
- `docs/RESEARCH_CATALOGUE_SOURCE_AUDIT.md`
- `docs/GIT_CHECKPOINT_READINESS.md` (this report)

### 2.4 Canonical Research-Pilot Records (Safe for Feature Commits — Explicitly `unverified`)

**Untracked & New (10 files under `knowledge-base/research-pilot/`):**
- Schemes (4):
  - `knowledge-base/research-pilot/schemes/SCH-IN-ABPMJAY-0001.json`
  - `knowledge-base/research-pilot/schemes/SCH-IN-PMUY-0001.json`
  - `knowledge-base/research-pilot/schemes/SCH-KA-ANNA-BHAGYA-0001.json`
  - `knowledge-base/research-pilot/schemes/SCH-KA-SHAKTI-0001.json`
- Sources (6):
  - `knowledge-base/research-pilot/sources/SRC-IN-ABPMJAY-NHA-2026.json`
  - `knowledge-base/research-pilot/sources/SRC-IN-ABPMJAY-PIB-2026.json`
  - `knowledge-base/research-pilot/sources/SRC-IN-PMUY-2026.json`
  - `knowledge-base/research-pilot/sources/SRC-KA-AHARA-PORTAL-2026.json`
  - `knowledge-base/research-pilot/sources/SRC-KA-ANNA-BHAGYA-2026.json`
  - `knowledge-base/research-pilot/sources/SRC-KA-SHAKTI-2026.json`

### 2.5 Provisional / Unverified Policy Research (EXCLUDE — Keep Untracked)

These 17 pre-existing PMAY-U 2.0 files must remain untracked and untouched:
- Research docs (10):
  - `docs/PMAY_U2_ELIGIBILITY_HUMAN_REVIEW.md`
  - `docs/PMAY_U2_EVIDENCE_CLOSURE_MATRIX.md`
  - `docs/PMAY_U2_GEOGRAPHY_REAL_DATA_VALIDATION.md`
  - `docs/PMAY_U2_IMPLEMENTATION_READINESS_ROADMAP.md`
  - `docs/PMAY_U2_MOHUA_CLARIFICATION_REQUESTS.md`
  - `docs/PMAY_U2_OFFICIAL_DATA_SOURCE_ASSESSMENT.md`
  - `docs/PMAY_U2_POLICY_DECISION_LOG.md`
  - `docs/PMAY_U2_POLICY_INVENTORY_READINESS.md`
  - `docs/PMAY_U2_POLICY_RECONCILIATION_REPORT.md`
  - `docs/PMAY_U2_SOURCE_INVENTORY.md`
- Provisional knowledge-base JSONs (7):
  - `knowledge-base/eligibility-rules/RULE-IN-PMAYU2-COMMON-001.json`
  - `knowledge-base/eligibility-rules/RULE-IN-PMAYU2-COMMON-002.json`
  - `knowledge-base/schemes/SCH-IN-PMAYU2-0001.json`
  - `knowledge-base/sources/SRC-IN-PMAYU20-AHP-SOP-2026.json`
  - `knowledge-base/sources/SRC-IN-PMAYU20-FAQ-2026.json`
  - `knowledge-base/sources/SRC-IN-PMAYU20-FAQ-ASPX-2026.json`
  - `knowledge-base/sources/SRC-IN-PMAYU20-GUIDE-2024.json`

### 2.6 Local Secrets and Environment Files (EXCLUDE — Gitignored)

- `backend/.env` — verified ignored by `backend/.gitignore:5:.env` (SHA-256: `7410fd4fbea5f96842df78e2e5019c92e129392b9ab299b6c6f555b0cc3722ef`).

### 2.7 Database Files (EXCLUDE — Gitignored)

- `backend/surakshaSetu.db` — verified ignored by `.gitignore:226:*.db` (SHA-256: `311d03ed76bbdb4f60ef3c4f1449d693c599921d50c36716decc135c9e361ed7`).
- `backend/surakshasetu_researched.db` — verified ignored by `.gitignore:226:*.db`.
- `backend/backups/` — database backups created during promotion/governance operations (excluded).

### 2.8 Temporary Files and Generated Artifacts (EXCLUDE)

- OS metadata (5 untracked files): `.DS_Store`, `backend/.DS_Store`, `frontend/.DS_Store`, `knowledge-base/.DS_Store`, `language-services/.DS_Store`.
- Build/test caches (already gitignored): `frontend/dist/`, `frontend/node_modules/`, `backend/.venv/`, `backend/.pytest_cache/`.

### 2.9 Unrelated Existing User Work

- None outside the 17 PMAY-U 2.0 provisional policy-research files listed in Section 2.5 and the local `.env`/DB files in Sections 2.6–2.7.

---

## 3. Safeguard Verification Results

1. **Secrets & Environment Isolation:**
   - `git check-ignore -v backend/.env backend/surakshaSetu.db backend/surakshasetu_researched.db` confirmed all three are ignored by `.gitignore` / `backend/.gitignore`.
   - No hardcoded secrets or credentials exist in tracked modifications or new files.
2. **Research-Pilot Record Integrity:**
   - All 10 JSON files under `knowledge-base/research-pilot/` were verified to have `verification_status == "unverified"`.
   - All 4 scheme JSON files under `knowledge-base/research-pilot/schemes/` were verified to have `eligibility_rule_ids == []`.
3. **Normal vs. Research DB Separation:**
   - `backend/surakshaSetu.db` and `backend/.env` remained untouched during the audit (SHA-256 checksums recorded above).
4. **Provisional PMAY-U 2.0 Preservation:**
   - All 17 PMAY-U 2.0 provisional files and all 5 `.DS_Store` files remain untracked and unmodified.

---

## 4. Verification & Test Results

| Check | Command | Result |
|---|---|---|
| Backend test suite | `cd backend && PYTHONPATH=. .venv/bin/pytest tests/` | **447 passed, 0 failed** (14.96s) |
| Backend dependency check | `cd backend && .venv/bin/pip check` | **Passed** (`No broken requirements found.`) |
| Frontend test suite | `cd frontend && npm test` | **61 passed, 0 failed** across 4 test files (4.22s): `App.test.tsx` (47), `i18n.test.tsx` (6), `MvpPanels.test.tsx` (5), `AssistantPanel.test.tsx` (3) |
| Frontend production build | `cd frontend && npm run build` | **Passed** (`tsc -b && vite build`, 163ms; non-blocking Vite chunk-size notice for `dist/assets/index-eA8F7pAv.js` at 515.37 kB) |
| Git whitespace / conflict check | `git diff --check` | **Passed** (exit code `0`) |

---

## 5. Proposed Logical Commit Groups (Selective Staging Only — Never `git add .`)

### Commit 1: Backend taxonomy, multi-level search, research runtime & safe promotion
- **Suggested commit message:** `feat(backend): add multi-level scheme search, research runtime, and promotion CLI`
- **Files:**
  - `.gitignore`
  - `backend/app/api/routes/health.py`
  - `backend/app/core/config.py`
  - `backend/app/db/repositories.py`
  - `backend/app/schemas/knowledge_base/scheme.py`
  - `backend/app/schemas/scheme_discovery.py`
  - `backend/app/services/scheme_search.py`
  - `backend/app/cli/research_catalogue.py`
  - `backend/app/cli/promote_research.py`
  - `backend/tests/test_scheme_search.py`
  - `backend/tests/test_research_catalogue.py`
  - `backend/tests/test_promote_research.py`
  - `scripts/run_normal.sh`
  - `scripts/run_researched.sh`
  - `scripts/promote_research_records.sh`

### Commit 2: Frontend localization (`en`, `kn`, `hi`, `ta`, `te`)
- **Suggested commit message:** `feat(frontend): add 5-language i18next localization and coverage tests`
- **Files:**
  - `frontend/package.json`
  - `frontend/package-lock.json`
  - `frontend/src/main.tsx`
  - `frontend/src/i18n/index.ts`
  - `frontend/src/i18n/locales/en.json`
  - `frontend/src/i18n/locales/hi.json`
  - `frontend/src/i18n/locales/kn.json`
  - `frontend/src/i18n/locales/ta.json`
  - `frontend/src/i18n/locales/te.json`
  - `frontend/src/i18n.test.tsx`

### Commit 3: Frontend UX redesign, Search/Explore separation, routing & eligibility safeguards
- **Suggested commit message:** `feat(frontend): redesign discovery UX, separate Search/Explore, and harden eligibility UI`
- **Files:**
  - `frontend/src/App.tsx`
  - `frontend/src/styles/index.css`
  - `frontend/src/utils/routing.ts`
  - `frontend/src/hooks/useBackendHealth.ts`
  - `frontend/src/services/api.ts`
  - `frontend/src/types/health.ts`
  - `frontend/src/types/schemes.ts`
  - `frontend/src/components/layout/Header.tsx`
  - `frontend/src/components/layout/Footer.tsx`
  - `frontend/src/components/common/BackendStatus.tsx`
  - `frontend/src/components/common/Breadcrumb.tsx`
  - `frontend/src/components/search/SearchPanel.tsx`
  - `frontend/src/components/categories/CategoryGrid.tsx`
  - `frontend/src/components/schemes/SchemeResults.tsx`
  - `frontend/src/components/schemes/SchemeDetails.tsx`
  - `frontend/src/components/eligibility/EligibilityPanel.tsx`
  - `frontend/src/components/assistant/AssistantPanel.tsx`
  - `frontend/src/components/assistant/IntegrationStatusBadge.tsx`
  - `frontend/src/components/admin/AdminGovernancePanel.tsx`
  - `frontend/src/App.test.tsx`
  - `frontend/src/components/AssistantPanel.test.tsx`
  - `frontend/src/components/MvpPanels.test.tsx`

### Commit 4: Unverified research-pilot catalogue & milestone documentation
- **Suggested commit message:** `docs(research-pilot): add unverified pilot records and governance reports`
- **Files:**
  - `knowledge-base/research-pilot/schemes/SCH-IN-ABPMJAY-0001.json`
  - `knowledge-base/research-pilot/schemes/SCH-IN-PMUY-0001.json`
  - `knowledge-base/research-pilot/schemes/SCH-KA-ANNA-BHAGYA-0001.json`
  - `knowledge-base/research-pilot/schemes/SCH-KA-SHAKTI-0001.json`
  - `knowledge-base/research-pilot/sources/SRC-IN-ABPMJAY-NHA-2026.json`
  - `knowledge-base/research-pilot/sources/SRC-IN-ABPMJAY-PIB-2026.json`
  - `knowledge-base/research-pilot/sources/SRC-IN-PMUY-2026.json`
  - `knowledge-base/research-pilot/sources/SRC-KA-AHARA-PORTAL-2026.json`
  - `knowledge-base/research-pilot/sources/SRC-KA-ANNA-BHAGYA-2026.json`
  - `knowledge-base/research-pilot/sources/SRC-KA-SHAKTI-2026.json`
  - `docs/CONSOLIDATED_PRODUCT_REDESIGN_AND_DATA_GOVERNANCE_REPORT.md`
  - `docs/MAIN_APPLICATION_INTEGRATION_READINESS.md`
  - `docs/RESEARCH_CATALOGUE_SOURCE_AUDIT.md`
  - `docs/GIT_CHECKPOINT_READINESS.md`

---

## 6. Known Limitations & Recommendation

- **Known limitations:**
  - Vite production build emits a non-blocking chunk-size warning for `dist/assets/index-eA8F7pAv.js` (515.37 kB > 500 kB).
  - Research-pilot records are intentionally marked `unverified` with empty `eligibility_rule_ids` until human policy review.
  - External teammate services (AI reasoning, RAG retrieval, and language services) remain optional/independent integrations.
- **Recommendation:** **READY FOR SELECTIVE COMMITS AND PUSH** upon explicit project-owner approval, using explicit `git add <paths>` for the four commit groups above and strictly excluding `backend/.env`, `backend/*.db`, `backend/backups/`, `.DS_Store`, and all 17 PMAY-U 2.0 provisional policy-research files.
