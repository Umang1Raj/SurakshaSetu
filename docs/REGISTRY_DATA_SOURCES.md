# Nationwide Registry Reference Data

This document records the evidence used for the checked-in jurisdiction roster. It describes only administrative reference data; it does not establish portal or scheme coverage.

## Source snapshot

The roster contains one application-owned Central Government entry, 28 States and 8 Union Territories. The LGD homepage reported 36 State/UTs, including 28 States and 8 UTs, and showed its data update time as **11 December 2026, 08:00 IST** when retrieved on **11 December 2026**. The live LGD State/UT code directory showed all 36 rows and the columns `S No`, `State LGD Code`, `State Name (In English)`, `State Name (In Local language)`, `State or UT`, `Census 2001 Code`, `Census2011 Code`, and detail/history/order/map links. The seed uses only the English name, State/UT classification, and LGD code; it does not fill Census codes or infer missing values.

The data.gov.in LGD States resource showed an update date of **2 December 2026** at retrieval. It identifies the Ministry of Panchayati Raj as publisher and says the dataset contains LGD codes for States; its resource page did not expose field names in the visible `Fields` metadata. It is therefore recorded as a dataset publication/update cross-check; the live LGD directory table is the actual source for the seed's name/code/type mappings.

The official LGD State/UT table is the code and classification source. The National Portal of India directory independently lists 36 State/UT names. The Ministry of Home Affairs Union Territories Division cross-checks the eight UTs, including the merged Dadra and Nagar Haveli and Daman and Diu territory, Jammu and Kashmir, and Ladakh.

Sources:

- [Local Government Directory (LGD), Ministry of Panchayati Raj](https://lgdirectory.gov.in/) — authoritative directory overview, 36 total / 28 States / 8 UTs, latest displayed update timestamp, and State/UT code directory link.
- [LGD Codes of States/Union Territories](https://lgdirectory.gov.in/globalviewstateforcitizen.do) — current live roster and source columns. Retrieved 11 December 2026; the page reported its generated timestamp in its footer.
- [Open Government Data: Local Government Directory (LGD) - States](https://data.gov.in/resource/local-government-directory-lgd-states) — Ministry of Panchayati Raj resource metadata; page updated 2 December 2026 when retrieved, monthly update cadence, and description of State LGD codes.
- [National Portal of India: State / UT Directory](https://www.india.gov.in/directory/contact-directory/state-uts) — independent roster cross-check; page reports 36 entries.
- [Ministry of Home Affairs: Union Territories Division](https://www.mha.gov.in/index.php/union-territories-division) — independent eight-UT cross-check.

The older DILRMP-MIS 3.0 State List URL was not used as evidence: it now redirects to the authenticated MIS 4.0 sign-in and identifies the old system as closed after 14 October 2024.

## Code system and internal identity

State and UT external codes use the **Local Government Directory (LGD)** code system. Each code is stored as a string in `external_code`; no code is inferred from a name. The central record uses the stable application-controlled ID `central-government` and has no invented external code.

Application IDs (`state-*`, `ut-*`, and `central-government`) are immutable SurakshaSetu identities. Display-name changes, aliases and external-code changes must not change an internal ID. The checked-in dataset is `knowledge-base/reference/jurisdictions.json`. Each row records the source URL and retrieval timestamp; dataset-level metadata records the code system, update timestamps, source URLs and expected counts. Retrieved **11 December 2026 at 09:17 IST**.

No external-code gaps were found in the 36 live LGD State/UT rows. The central entry intentionally has none. Because the OGD resource's visible metadata does not expose a field schema, future refreshes should download and inspect the current original resource, retain its source snapshot/checksum in review notes, and compare its actual fields and all 36 code/name/type mappings against the official LGD code directory before replacing this checked-in data.

## Updating names, aliases, and codes

Reference updates are explicit local operations. Validate without writing from `backend/` using:

```sh
python -m app.cli.seed_jurisdictions --check
```

After an operator has reviewed the checked-in snapshot and applied the database migration, insert missing entries with:

```sh
python -m app.cli.seed_jurisdictions --apply
```

The command never downloads data or runs migrations. Re-running it is idempotent. It does not overwrite existing canonical names, aliases, active flags, or other reviewer metadata. Conflicting internal identities or external codes fail safely and require manual review. Alias records must include their evidence URL and review timestamp. Changes to source mappings, names or codes should be reviewed against the official directories above and recorded in version control.

This reference dataset does not contain real authorities, portals, schemes, source documents or eligibility rules. No production scheme catalog or nationwide scheme coverage is implied.
