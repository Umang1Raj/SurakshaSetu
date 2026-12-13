"""Lazy sentence-transformer adapter used by the FAISS retrieval index."""
from __future__ import annotations
from typing import Sequence
import numpy as np

class SentenceTransformerEmbedder:
    """CPU-first adapter; model weights are downloaded on first use."""
    def __init__(self, model_name: str = "sentence-transformers/all-MiniLM-L6-v2") -> None:
        self.model_name = model_name
        self._model = None
    def encode(self, texts: Sequence[str]) -> np.ndarray:
        if self._model is None:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self.model_name, device="cpu")
        vectors = self._model.encode(list(texts), convert_to_numpy=True, normalize_embeddings=True, show_progress_bar=False)
        return np.asarray(vectors, dtype="float32")
