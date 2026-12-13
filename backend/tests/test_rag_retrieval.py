from __future__ import annotations
import hashlib
from pathlib import Path
import numpy as np
from fastapi.testclient import TestClient
from app.core.config import Settings
from app.main import create_app
from app.schemas.knowledge_base import SourceRecord
from app.services.rag import RAGService
from app.services.rag.documents import chunk_page_text, is_official_government_url

class FakeEmbedder:
    model_name = "synthetic-test-embedder"
    def _encode(self, texts: list[str]) -> np.ndarray:
        vectors = np.zeros((len(texts), 16), dtype="float32")
        for row, text in enumerate(texts):
            for word in text.lower().split():
                slot = int(hashlib.sha256(word.encode()).hexdigest()[:8], 16) % 16
                vectors[row, slot] += 1.0
        return vectors

    def encode_documents(self, texts: list[str]) -> np.ndarray:
        return self._encode(texts)

    def encode_query(self, query: str) -> np.ndarray:
        return self._encode([query])

def source_record(status: str = "unverified", *, source_id: str = "SRC-TST-0001", supersedes: list[str] | None = None) -> SourceRecord:
    payload = {"source_id": source_id, "title": "Synthetic Rural Housing Guidance",
        "url": "https://example.gov.in/synthetic-guidance.pdf", "publisher": "Synthetic Government Department",
        "source_type": "scheme_guideline", "jurisdiction": {"level": "central", "name": "India"},
        "published_at": "2025-01-01", "retrieved_at": "2026-12-13T10:00:00Z",
        "last_checked_at": "2026-12-13T10:00:00Z", "verification_status": status,
        "reviewed_at": "2026-12-13T10:00:00Z" if status == "verified" else None,
        "reviewed_by": "synthetic-reviewer" if status == "verified" else None,
        "supersedes_source_ids": supersedes or []}
    return SourceRecord.model_validate(payload)

def test_chunking_keeps_page_provenance_and_bounds() -> None:
    chunks = chunk_page_text("Eligibility overview.\n\n" + ("rural housing assistance document " * 130),
        page_number=7, max_words=80, overlap_words=10)
    assert len(chunks) > 1
    assert all(c["page_number"] == 7 and c["text"] for c in chunks)

def test_official_domain_detection_is_not_substring_based() -> None:
    assert is_official_government_url("https://ministry.gov.in/file.pdf")
    assert is_official_government_url("https://data.nic.in/file.pdf")
    assert not is_official_government_url("https://gov.in.attacker.example/file.pdf")
    assert not is_official_government_url("http://ministry.gov.in/file.pdf")

def test_txt_document_extraction_and_sha256(tmp_path: Path) -> None:
    from app.services.rag.documents import extract_document_pages, sha256_file
    path = tmp_path / "synthetic.txt"
    path.write_text("Synthetic document paragraph.", encoding="utf-8")
    assert extract_document_pages(path) == [(None, "Synthetic document paragraph.")]
    assert len(sha256_file(path)) == 64

def test_document_ingestion_pipeline_accepts_synthetic_text_file(tmp_path: Path) -> None:
    document = tmp_path / "guidance.txt"
    document.write_text("Synthetic rural housing assistance document.", encoding="utf-8")
    service = RAGService(tmp_path / "index", embedder=FakeEmbedder())
    result = service.ingest_document(document, source_record(), scheme_ids=["SCH-TST-0001"])
    assert result["added_documents"] == 1
    chunk = service.index.chunks[0]
    assert chunk["page_number"] is None
    assert chunk["document_sha256"] == hashlib.sha256(document.read_bytes()).hexdigest()

def test_index_deduplicates_document_and_persists(tmp_path: Path) -> None:
    service, source = RAGService(tmp_path, embedder=FakeEmbedder()), source_record()
    pages = [(3, "Rural housing assistance provides support for eligible households.")]
    digest = hashlib.sha256(b"synthetic-pdf").hexdigest()
    first = service.ingest_pages(pages, source, document_sha256=digest, scheme_ids=["SCH-TST-0001"])
    second = service.ingest_pages(pages, source, document_sha256=digest, scheme_ids=["SCH-TST-0001"])
    assert first == {"added_documents": 1, "skipped_documents": 0, "added_chunks": 1}
    assert second == {"added_documents": 0, "skipped_documents": 1, "added_chunks": 0}
    reopened = RAGService(tmp_path, embedder=FakeEmbedder())
    result = reopened.query("rural housing assistance", include_unverified=True)
    item = result["results"][0]
    assert result["result_count"] == 1
    assert (item["source_id"], item["scheme_ids"], item["page_number"]) == ("SRC-TST-0001", ["SCH-TST-0001"], 3)
    assert item["citation"]["url"] == source.url
    assert item["verification_status"] == "unverified"
    assert result["eligibility_decision_made"] is False

def test_unverified_sources_are_excluded_by_default(tmp_path: Path) -> None:
    service = RAGService(tmp_path, embedder=FakeEmbedder())
    service.ingest_pages([(1, "Synthetic scheme document contains housing information.")],
        source_record(), document_sha256=hashlib.sha256(b"doc").hexdigest())
    assert service.query("housing")["result_count"] == 0
    assert service.query("housing", include_unverified=True)["result_count"] == 1

def test_review_metadata_update_does_not_reembed_document(tmp_path: Path) -> None:
    service = RAGService(tmp_path, embedder=FakeEmbedder())
    digest = hashlib.sha256(b"same-doc").hexdigest()
    service.ingest_pages([(1, "Synthetic housing source.")], source_record(), document_sha256=digest)
    service.ingest_pages([(1, "Synthetic housing source.")], source_record("verified"), document_sha256=digest)
    assert service.query("housing")["result_count"] == 1

def test_superseded_document_is_not_retrieved(tmp_path: Path) -> None:
    service = RAGService(tmp_path, embedder=FakeEmbedder())
    service.ingest_pages([(1, "Old synthetic housing guideline.")], source_record(), document_sha256=hashlib.sha256(b"old").hexdigest())
    service.ingest_pages([(1, "New synthetic housing guideline.")],
        source_record("verified", source_id="SRC-TST-0002", supersedes=["SRC-TST-0001"]),
        document_sha256=hashlib.sha256(b"new").hexdigest())
    old = [c for c in service.index.chunks if c["source_id"] == "SRC-TST-0001"]
    assert old and all(c["verification_status"] == "superseded" for c in old)

def test_conflicted_source_is_never_returned_and_warning_is_exposed(tmp_path: Path) -> None:
    service = RAGService(tmp_path, embedder=FakeEmbedder())
    service.ingest_pages([(2, "Conflicting policy statement for a synthetic scheme.")], source_record("verified"),
        document_sha256=hashlib.sha256(b"conflict").hexdigest(),
        policy_conflicts=["Two current circulars disagree on a synthetic date."])
    response = service.query("policy statement")
    assert response["result_count"] == 0
    assert response["governance_warnings"][0]["policy_conflicts"]

def test_retrieval_api_returns_evidence_without_eligibility_decision(tmp_path: Path) -> None:
    settings = Settings(app_name="RAG Test", service_name="surakshasetu-backend", app_version="0.1.0",
        environment="test", rag_index_dir=tmp_path)
    app = create_app(settings)
    app.state.rag_service = RAGService(tmp_path, embedder=FakeEmbedder())
    app.state.rag_service.ingest_pages([(4, "Synthetic rural housing evidence and document citation.")],
        source_record("verified"), document_sha256=hashlib.sha256(b"api-doc").hexdigest(),
        scheme_ids=["SCH-TST-0001"])
    with TestClient(app) as client:
        health = client.get("/health")
        response = client.post("/api/v1/retrieval/query", json={"query": "rural housing evidence"})
    assert health.status_code == 200 and health.json()["status"] == "healthy"
    assert response.status_code == 200
    payload = response.json()
    assert payload["eligibility_decision_made"] is False
    assert payload["results"][0]["page_number"] == 4
    assert payload["results"][0]["source_id"] == "SRC-TST-0001"
