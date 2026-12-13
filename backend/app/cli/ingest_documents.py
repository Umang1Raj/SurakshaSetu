"""Ingest an official PDF, DOCX, TXT or Markdown document into the local FAISS evidence index.

Run from backend/:
python -m app.cli.ingest_documents --document ../documents/guideline.pdf --source ../knowledge-base/sources/SRC-XX-0001.json --scheme-id SCH-XX-0001
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from app.core.config import get_settings
from app.schemas.knowledge_base import SourceRecord
from app.services.rag import RAGService

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--document", required=True, type=Path, help="PDF, DOCX, TXT or Markdown file")
    parser.add_argument("--source", required=True, type=Path, help="Existing canonical source JSON record")
    parser.add_argument("--scheme-id", action="append", default=[], help="Linked scheme ID; repeatable")
    parser.add_argument("--policy-conflict", action="append", default=[], help="Unresolved conflict note; repeatable")
    parser.add_argument("--allow-non-official", action="store_true", help="Allow non-government URL as unverified research material")
    args = parser.parse_args()
    if not args.document.is_file() or not args.source.is_file():
        parser.error("Document and source record paths must exist.")
    source = SourceRecord.model_validate_json(args.source.read_text(encoding="utf-8"))
    settings = get_settings()
    service = RAGService(settings.rag_index_dir, model_name=settings.rag_embedding_model)
    try:
        result = service.ingest_document(args.document, source, scheme_ids=args.scheme_id,
            policy_conflicts=args.policy_conflict, allow_non_official=args.allow_non_official)
    except (ValueError, RuntimeError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
