# SurakshaSetu Document Ingestion and RAG Retrieval

## Responsibility boundary

This service retrieves evidence from documents and returns source-backed passages. It does **not** evaluate eligibility, author eligibility rules, or override the deterministic eligibility engine. Retrieved passages are context for the AI reasoning service only.

## Embedding and vector index

The initial CPU-friendly multilingual candidate is `intfloat/multilingual-e5-small` (384-dimensional embeddings; supports 100 languages, including major Indian languages). It requires `passage:` prefixes for document chunks and `query:` prefixes for searches; the adapter applies both. The model card notes that low-resource languages may perform worse. The implementation normalizes vectors and uses FAISS `IndexFlatIP`; inner-product scores therefore represent cosine similarity. This is an exact-search baseline, not a quality guarantee. Before production use, benchmark it against a reviewer-labelled query set in English and target Indian languages for recall, citation correctness and latency. Model weights are downloaded lazily on first real ingestion/query and are never committed.

The local index stores `chunks.faiss` and aligned `chunks.json` metadata under `RAG_INDEX_DIR` (default `backend/data/rag-index`, ignored by Git). Rebuild it from original documents and source records if corrupted; do not commit citizen data or downloaded source PDFs.

## Ingest

PDF, DOCX, TXT and Markdown are supported. PDF page numbers are preserved. DOCX/TXT/Markdown page numbers are null because their pagination is not stable. Scanned PDFs without a text layer fail closed; OCR is not silently attempted.

Create/reuse a canonical source JSON record under `knowledge-base/sources/`. The CLI validates it with the existing `SourceRecord` Pydantic model. By default, ingestion accepts HTTPS URLs on `.gov.in` or `.nic.in`. Domain matching is a preliminary allowlist check, not proof of authenticity. Non-official research sources require `--allow-non-official` and cannot be marked verified. The CLI ingests a local document file; download documents through the team's approved research process and retain the original URL in the source record.

Run from `backend/`:

```bash
python -m app.cli.ingest_documents --document ../documents/official-guideline.pdf \
  --source ../knowledge-base/sources/SRC-XX-0001.json --scheme-id SCH-XX-0001
```

Repeat `--scheme-id` for additional scheme links. Use `--policy-conflict "description"` to retain unresolved conflicts. Conflicted sources remain in the audit metadata but are never returned as evidence. SHA-256 deduplication prevents identical bytes being embedded twice; re-ingesting the same document updates its review metadata without re-embedding. A changed document version under the same source ID, or an explicit `supersedes_source_ids` link, marks old passages superseded. Refresh the index after source governance changes.

Do not alter a canonical source's verification status to force ingestion. In particular, provisional PMAY material must remain unverified. The index preserves the source status as recorded in the source JSON.

## Query API

- `GET /health`
- `POST /api/v1/retrieval/query`

Request:

```json
{
  "query": "What does the official guideline say about housing assistance?",
  "top_k": 5,
  "scheme_id": "SCH-XX-0001"
}
```

Response shape:

```json
{
  "query": "housing assistance",
  "results": [{
    "text": "Source passage...",
    "scheme_ids": ["SCH-XX-0001"],
    "source_id": "SRC-XX-0001",
    "document_title": "Guideline title",
    "source_url": "https://department.gov.in/guideline.pdf",
    "published_at": "2025-01-01",
    "page_number": 12,
    "verification_status": "verified",
    "document_sha256": "sha256...",
    "score": 0.81,
    "citation": {
      "source_id": "SRC-XX-0001",
      "title": "Guideline title",
      "url": "https://department.gov.in/guideline.pdf",
      "page_number": 12
    }
  }],
  "result_count": 1,
  "retrieval_method": "faiss_inner_product_cosine",
  "eligibility_decision_made": false,
  "governance_warnings": []
}
```

The public query API returns verified sources only; callers cannot request unverified material through this endpoint. Internal research code may explicitly call the service layer with `include_unverified=True` to inspect `unverified` and `in_review` material, with its status retained in every result. Conflicting, superseded and unavailable sources, and any source with unresolved policy conflicts, are never returned as evidence. Governance warnings identify non-verified/conflicted source records present in the index. Similarity is a ranking score, not a confidence or eligibility score.

## Refresh and testing

Re-run the ingestion command after a source document or its review metadata changes. Identical content is deduplicated by SHA-256; metadata-only review changes do not require re-embedding. A new document version is appended and the previous version is marked superseded where the source ID is reused or a supersedes link is provided.

Install dependencies from `backend/`:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest tests/test_rag_retrieval.py -q
```

Tests use synthetic text and a deterministic fake embedder. They validate chunk/page provenance, deduplication, persistence, verification filtering, conflict handling, supersession and API contracts without downloading model weights. No real government scheme facts or PDFs are bundled in this change.
