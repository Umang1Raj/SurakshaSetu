# SurakshaSetu System Architecture

- **Main Application (FastAPI + React):** Owns scheme discovery, deterministic eligibility evaluation (`eligibility_gate.py`, `eligibility_aggregator.py`), policy governance, and orchestration.
- **Independent Services (Teammates 1–3):**
  - **AI Reasoning Service:** Explanatory answers grounded in retrieved chunks. Never decides eligibility.
  - **RAG Retrieval Service:** Document chunking, embeddings, and FAISS retrieval with source provenance.
  - **Language Services:** STT (with explicit consent & transcript confirmation), translation, and TTS.
