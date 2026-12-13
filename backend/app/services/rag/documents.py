"""PDF, DOCX and text extraction with provenance-aware chunking."""
from __future__ import annotations
import hashlib
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from pypdf import PdfReader
from app.schemas.knowledge_base import SourceRecord

def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()

def is_official_government_url(url: str) -> bool:
    """Recognize common Indian government domains; this is a hint, not proof of authenticity."""
    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower().rstrip(".")
    return parsed.scheme.lower() == "https" and (
        host == "gov.in" or host.endswith(".gov.in") or host == "nic.in" or host.endswith(".nic.in")
    )

def clean_page_text(text: str) -> str:
    text = text.replace("\x00", " ").replace("\u00ad", "")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()

def extract_document_pages(path: Path) -> list[tuple[int | None, str]]:
    """Extract PDF page text or DOCX/TXT/Markdown text. Non-PDF pagination is null."""
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        reader = PdfReader(str(path), strict=False)
        if reader.is_encrypted:
            raise ValueError("Encrypted PDFs are not supported.")
        pages = [(number, clean_page_text(page.extract_text() or "")) for number, page in enumerate(reader.pages, 1)]
    elif suffix == ".docx":
        from docx import Document
        document = Document(str(path))
        body = "\n\n".join(p.text for p in document.paragraphs if p.text.strip())
        pages = [(None, clean_page_text(body))]
    elif suffix in {".txt", ".md"}:
        pages = [(None, clean_page_text(path.read_text(encoding="utf-8")))]
    else:
        raise ValueError("Unsupported document type. Use PDF, DOCX, TXT or Markdown.")
    pages = [(number, text) for number, text in pages if text]
    if not pages:
        raise ValueError("No extractable text found. Scanned PDFs require an approved OCR workflow.")
    return pages

def _split_long_paragraph(words: list[str], max_words: int, overlap_words: int) -> list[list[str]]:
    result, start = [], 0
    while start < len(words):
        end = min(start + max_words, len(words))
        result.append(words[start:end])
        if end == len(words):
            break
        start = max(end - overlap_words, start + 1)
    return result

def chunk_page_text(text: str, *, page_number: int | None, max_words: int = 350, overlap_words: int = 60) -> list[dict[str, Any]]:
    """Group paragraphs into bounded chunks without crossing PDF page boundaries."""
    if max_words < 50 or overlap_words < 0 or overlap_words >= max_words:
        raise ValueError("Chunk size must be >=50 words and overlap must be smaller than chunk size.")
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", clean_page_text(text)) if p.strip()]
    chunks, current, current_count = [], [], 0
    def flush() -> None:
        nonlocal current, current_count
        if current:
            chunks.append("\n\n".join(current))
            current, current_count = [], 0
    for paragraph in paragraphs:
        words = paragraph.split()
        if len(words) > max_words:
            flush()
            chunks.extend(" ".join(part) for part in _split_long_paragraph(words, max_words, overlap_words))
            continue
        if current and current_count + len(words) > max_words:
            flush()
        current.append(paragraph)
        current_count += len(words)
    flush()
    return [
        {"page_number": page_number, "text": chunk, "chunk_ordinal": ordinal}
        for ordinal, chunk in enumerate(chunks, 1) if chunk.strip()
    ]

def prepare_document_chunks(
    document_path: Path,
    source: SourceRecord,
    *,
    scheme_ids: list[str] | None = None,
    policy_conflicts: list[str] | None = None,
    allow_non_official: bool = False,
    max_words: int = 350,
    overlap_words: int = 60,
) -> list[dict[str, Any]]:
    """Build provenance-rich chunks from a document and canonical source record."""
    official_domain = is_official_government_url(source.url)
    if not official_domain and not allow_non_official:
        raise ValueError("Only HTTPS sources on .gov.in or .nic.in domains are accepted by default.")
    if not official_domain and source.verification_status.value == "verified":
        raise ValueError("A non-government-domain document cannot be ingested as a verified government source.")
    document_hash = sha256_file(document_path)
    chunks = []
    for page_number, page_text in extract_document_pages(document_path):
        for item in chunk_page_text(page_text, page_number=page_number, max_words=max_words, overlap_words=overlap_words):
            identity = f"{document_hash}:{page_number}:{item['chunk_ordinal']}:{item['text']}"
            chunks.append({
                "chunk_id": hashlib.sha256(identity.encode("utf-8")).hexdigest()[:24],
                "text": item["text"],
                "scheme_ids": list(scheme_ids or []),
                "source_id": source.source_id,
                "document_title": source.title,
                "source_url": source.url,
                "publisher": source.publisher,
                "published_at": source.published_at.isoformat() if source.published_at else None,
                "effective_from": source.effective_from.isoformat() if source.effective_from else None,
                "effective_until": source.effective_until.isoformat() if source.effective_until else None,
                "retrieved_at": source.retrieved_at.isoformat(),
                "last_checked_at": source.last_checked_at.isoformat() if source.last_checked_at else None,
                "source_type": source.source_type.value,
                "jurisdiction": source.jurisdiction.model_dump(mode="json"),
                "page_number": page_number,
                "verification_status": source.verification_status.value,
                "reviewed_at": source.reviewed_at.isoformat() if source.reviewed_at else None,
                "reviewed_by": source.reviewed_by,
                "document_sha256": document_hash,
                "official_domain": official_domain,
                "policy_conflicts": list(policy_conflicts or []),
                "evidence_location": source.evidence_location,
                "supersedes_source_ids": list(source.supersedes_source_ids),
            })
    return chunks
