# PMAY-U 2.0 Geographic Data Limitations

1. **Statutory Towns Date Gap (01.08.2022)**: The official PMAY Statutory Towns Excel/PDF (`6304713ba163b-Statutory%20Town-01.08.2022.xlsx`) is dated `01.08.2022`. Towns notified by States/UTs after August 1, 2022 are absent; callers must pass `dataset_complete=False` until post-2022 notifications are ingested, causing unmatched lookups to fail closed to `UNKNOWN` rather than `NOT_MATCHED`.
2. **No Polygons or Boundaries**: Neither the Statutory Towns nor Planning Areas datasets contain GIS polygons, ward boundaries, or PIN codes. Resolution is strictly code/name-based, not polygon-level.
3. **PIN Code Limitations**: PIN codes are postal delivery routes that cross district and urban-rural boundaries; PIN-code-only input always returns `UNKNOWN`.
4. **LGD Access & Scope**: LGD bulk downloads (`lgdirectory.gov.in`) are CAPTCHA-gated and NAPIX APIs require government registration. LGD establishes ULB identity, not PMAY scheme coverage.
5. **Planning-Authority Granularity**: An entry in `Planning Areas` lists villages/towns mapped to a Development Authority; it does not prove that un-listed areas in the same district are covered or excluded.
