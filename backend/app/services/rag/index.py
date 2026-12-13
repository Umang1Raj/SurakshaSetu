"""Persistent FAISS index with aligned JSON provenance metadata."""
from __future__ import annotations
import json
import os
from pathlib import Path
from typing import Any, Protocol
import faiss
import numpy as np

class Embedder(Protocol):
    model_name: str
    def encode_documents(self, texts: list[str]) -> np.ndarray: ...
    def encode_query(self, query: str) -> np.ndarray: ...

class FaissDocumentIndex:
    def __init__(self, index_dir: Path, embedder: Embedder) -> None:
        self.index_dir, self.embedder = Path(index_dir), embedder
        self.index_path, self.metadata_path = self.index_dir / "chunks.faiss", self.index_dir / "chunks.json"
        self.model_name = getattr(embedder, "model_name", "custom-embedder")
        self.index: faiss.Index | None = None
        self.chunks: list[dict[str, Any]] = []
        self._load()

    @property
    def count(self) -> int:
        return len(self.chunks)

    def _load(self) -> None:
        if not self.index_path.exists() and not self.metadata_path.exists():
            return
        if not self.index_path.exists() or not self.metadata_path.exists():
            raise RuntimeError("RAG index is incomplete: both FAISS and metadata files are required.")
        self.index = faiss.read_index(str(self.index_path))
        self.chunks = json.loads(self.metadata_path.read_text(encoding="utf-8"))
        if self.index.ntotal != len(self.chunks):
            raise RuntimeError("RAG index and metadata counts do not match.")
        if any(chunk.get("embedding_model") != self.model_name for chunk in self.chunks):
            raise RuntimeError("Stored index uses a different embedding model; rebuild it before querying.")

    def add_chunks(self, chunks: list[dict[str, Any]]) -> dict[str, int]:
        if not chunks:
            return {"added_documents": 0, "skipped_documents": 0, "added_chunks": 0}
        chunks = [dict(chunk, embedding_model=self.model_name) for chunk in chunks]
        incoming_hashes = {c["document_sha256"] for c in chunks}
        existing_hashes = {c["document_sha256"] for c in self.chunks}
        new_hashes = incoming_hashes - existing_hashes
        changed_metadata = False

        # Re-ingesting identical bytes updates review metadata without recomputing embeddings.
        incoming_by_id = {c["chunk_id"]: c for c in chunks}
        for position, existing in enumerate(self.chunks):
            replacement = incoming_by_id.get(existing["chunk_id"])
            if replacement and replacement != existing:
                self.chunks[position] = replacement
                changed_metadata = True

        # A changed version under the same source ID, or an explicit supersedes link,
        # makes old passages non-retrievable while retaining their audit trail.
        new_source_ids = {c["source_id"] for c in chunks if c["document_sha256"] in new_hashes}
        superseded_ids = {
            source_id for c in chunks if c["document_sha256"] in new_hashes
            for source_id in c.get("supersedes_source_ids", [])
        }
        for old in self.chunks:
            if old["source_id"] in new_source_ids and old["document_sha256"] not in new_hashes:
                old["verification_status"] = "superseded"
                changed_metadata = True
            if old["source_id"] in superseded_ids:
                old["verification_status"] = "superseded"
                changed_metadata = True

        accepted = [c for c in chunks if c["document_sha256"] in new_hashes]
        if accepted:
            vectors = np.asarray(self.embedder.encode_documents([c["text"] for c in accepted]), dtype="float32")
            if vectors.ndim != 2 or vectors.shape[0] != len(accepted):
                raise ValueError("Embedder returned an invalid matrix shape.")
            faiss.normalize_L2(vectors)
            if self.index is None:
                self.index = faiss.IndexFlatIP(vectors.shape[1])
            elif self.index.d != vectors.shape[1]:
                raise ValueError("Embedding dimension changed; rebuild the index with one model.")
            self.index.add(vectors)
            self.chunks.extend(accepted)
            changed_metadata = True
        if changed_metadata:
            self._persist()
        return {
            "added_documents": len(new_hashes),
            "skipped_documents": len(incoming_hashes - new_hashes),
            "added_chunks": len(accepted),
        }

    def _persist(self) -> None:
        self.index_dir.mkdir(parents=True, exist_ok=True)
        index_tmp, metadata_tmp = self.index_dir / "chunks.faiss.tmp", self.index_dir / "chunks.json.tmp"
        faiss.write_index(self.index, str(index_tmp))
        metadata_tmp.write_text(json.dumps(self.chunks, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(index_tmp, self.index_path)
        os.replace(metadata_tmp, self.metadata_path)

    def search(self, query: str, *, top_k: int = 5, include_unverified: bool = False, scheme_id: str | None = None):
        warnings_by_source: dict[str, dict[str, Any]] = {}
        for chunk in self.chunks:
            status, conflicts = chunk.get("verification_status"), chunk.get("policy_conflicts") or []
            if status != "verified" or conflicts:
                warnings_by_source[chunk["source_id"]] = {
                    "source_id": chunk["source_id"],
                    "verification_status": status,
                    "policy_conflicts": conflicts,
                }
        if self.index is None or self.index.ntotal == 0:
            return [], list(warnings_by_source.values())
        vector = np.asarray(self.embedder.encode_query(query), dtype="float32")
        if vector.ndim != 2 or vector.shape != (1, self.index.d):
            raise ValueError("Query embedding dimension does not match the stored FAISS index.")
        faiss.normalize_L2(vector)
        scores, positions = self.index.search(vector, self.index.ntotal)
        results = []
        for score, position in zip(scores[0], positions[0]):
            if position < 0:
                continue
            chunk = self.chunks[int(position)]
            status = chunk.get("verification_status")
            if status != "verified" and not (include_unverified and status in {"unverified", "in_review"}):
                continue
            if chunk.get("policy_conflicts") or status in {"conflicting", "superseded", "unavailable"}:
                continue
            if scheme_id and scheme_id not in chunk.get("scheme_ids", []):
                continue
            result = dict(chunk)
            result["score"] = float(score)
            result["citation"] = {
                "source_id": chunk["source_id"], "title": chunk["document_title"],
                "url": chunk["source_url"], "page_number": chunk["page_number"],
            }
            results.append(result)
            if len(results) >= top_k:
                break
        return results, list(warnings_by_source.values())
