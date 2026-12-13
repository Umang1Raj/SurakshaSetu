"""Orchestration for governed document ingestion and evidence retrieval."""
from __future__ import annotations
from pathlib import Path
from typing import Any
from app.schemas.knowledge_base import SourceRecord
from .documents import chunk_page_text, is_official_government_url, prepare_document_chunks
from .embeddings import SentenceTransformerEmbedder
from .index import Embedder, FaissDocumentIndex

class RAGService:
    def __init__(self, index_dir: Path, *, model_name: str = "intfloat/multilingual-e5-small", embedder: Embedder | None = None) -> None:
        self.index_dir = Path(index_dir)
        self.embedder = embedder or SentenceTransformerEmbedder(model_name)
        self.index = FaissDocumentIndex(self.index_dir, self.embedder)

    @property
    def health(self) -> dict[str, Any]:
        return {"status": "healthy", "index_ready": self.index.count > 0, "indexed_chunks": self.index.count,
                "embedding_model": getattr(self.embedder, "model_name", "injected-test-embedder")}

    def ingest_document(self, document_path: Path, source: SourceRecord, *, scheme_ids: list[str] | None = None,
                        policy_conflicts: list[str] | None = None, allow_non_official: bool = False) -> dict[str, int]:
        chunks = prepare_document_chunks(Path(document_path), source, scheme_ids=scheme_ids,
                                         policy_conflicts=policy_conflicts, allow_non_official=allow_non_official)
        return self.index.add_chunks(chunks)

    def ingest_pages(self, pages: list[tuple[int | None, str]], source: SourceRecord, *, document_sha256: str,
                     scheme_ids: list[str] | None = None, policy_conflicts: list[str] | None = None) -> dict[str, int]:
        """Test/adapter entry point for already-extracted page text."""
        import hashlib
        chunks = []
        for page_number, text in pages:
            for item in chunk_page_text(text, page_number=page_number):
                identity = f"{document_sha256}:{page_number}:{item['chunk_ordinal']}:{item['text']}"
                chunks.append({
                    "chunk_id": hashlib.sha256(identity.encode()).hexdigest()[:24], "text": item["text"],
                    "scheme_ids": list(scheme_ids or []), "source_id": source.source_id,
                    "document_title": source.title, "source_url": source.url, "publisher": source.publisher,
                    "published_at": source.published_at.isoformat() if source.published_at else None,
                    "effective_from": source.effective_from.isoformat() if source.effective_from else None,
                    "effective_until": source.effective_until.isoformat() if source.effective_until else None,
                    "retrieved_at": source.retrieved_at.isoformat(),
                    "last_checked_at": source.last_checked_at.isoformat() if source.last_checked_at else None,
                    "source_type": source.source_type.value,
                    "jurisdiction": source.jurisdiction.model_dump(mode="json"),
                    "page_number": page_number, "verification_status": source.verification_status.value,
                    "reviewed_at": source.reviewed_at.isoformat() if source.reviewed_at else None,
                    "reviewed_by": source.reviewed_by, "document_sha256": document_sha256,
                    "official_domain": is_official_government_url(source.url),
                    "policy_conflicts": list(policy_conflicts or []), "evidence_location": source.evidence_location,
                    "supersedes_source_ids": list(source.supersedes_source_ids),
                })
        return self.index.add_chunks(chunks)

    def query(self, query: str, *, top_k: int = 5, include_unverified: bool = False, scheme_id: str | None = None) -> dict[str, Any]:
        results, warnings = self.index.search(query, top_k=top_k, include_unverified=include_unverified, scheme_id=scheme_id)
        return {"query": query, "results": results, "result_count": len(results),
                "retrieval_method": "faiss_inner_product_cosine", "eligibility_decision_made": False,
                "governance_warnings": warnings}
