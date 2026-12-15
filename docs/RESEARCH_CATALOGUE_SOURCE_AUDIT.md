# Research Catalogue Source Audit (Karnataka Pilot)

**Date:** 2026-12-15
**Status:** Research Preview (`verification_status: unverified`). All records await human policy review; `ELIGIBILITY_API_ENABLED` remains `false`.

## 1. Schemes Investigated & Live Source Verification (2026-12-15)

| Scheme | Official URLs Checked | Live Result | Record Created | Status |
|---|---|---|---|---|
| **Pradhan Mantri Ujjwala Yojana (Ujjwala 2.0)** | `https://pmuy.gov.in/about.html`, `https://pmuy.gov.in/ujjwala2.html` | **HTTP 200** | `SCH-IN-PMUY-0001`, `SRC-IN-PMUY-2026` | `unverified` |
| **Ayushman Bharat – PM-JAY** | `https://www.pib.gov.in/PressNoteDetails.aspx?ModuleId=3&NoteId=160081&lang=1&reg=48` | **HTTP 200** | `SCH-IN-ABPMJAY-0001`, `SRC-IN-ABPMJAY-PIB-2026` | `unverified` |
| **Karnataka Anna Bhagya** | `https://bengaluruurban.nic.in/en/scheme/anna-bhagya/`, `https://ahara.karnataka.gov.in/` | **HTTP 200** | `SCH-KA-ANNA-BHAGYA-0001`, `SRC-KA-ANNA-BHAGYA-2026` | `unverified` |
| **Karnataka Shakti Yojana** | `https://bengaluruurban.nic.in/en/scheme/shakti-scheme/` | **HTTP 200** | `SCH-KA-SHAKTI-0001`, `SRC-KA-SHAKTI-2026` | `unverified` |
| **PM-KISAN** | `https://www.pmkisan.gov.in/`, `https://pmkisan.gov.in/Documents/RevisedPM-KISANOperationalGuidelines%28English%29.pdf` | **TLS Error** (`CERTIFICATE_VERIFY_FAILED: unable to get local issuer certificate`) | _Not created_ | Blocked on TLS/CA verification |

## 2. Missing Primary Documents & Unresolved Eligibility Questions
- **PM-KISAN:** Excluded from pilot records until `pmkisan.gov.in` certificate chain is verified and operational guidelines PDF is inspected.
- **AB-PMJAY, Anna Bhagya, Shakti Yojana:** Currently backed by official PIB / district / state portal summaries; underlying NHA/MoHFW guidelines and Karnataka Government Orders (GOs) are required before encoding any deterministic eligibility rules.
- **PMAY-U 2.0:** Explicitly excluded from the research pilot catalogue pending MoHUA/State-UT clarifications.

## 3. Safe Display vs. Disabled Features
- **Safe in Research Mode (`./scripts/run_researched.sh`):** Scheme discovery, category/jurisdiction filtering, pagination, scheme detail view, official source links, last-checked dates, and `RESEARCH PREVIEW` banner.
- **Disabled:** Authoritative eligibility evaluation (`ELIGIBILITY_API_ENABLED=false`), LLM/RAG/Voice (optional, unconfigured).
