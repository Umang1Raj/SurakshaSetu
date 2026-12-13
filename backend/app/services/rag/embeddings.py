"""Lazy multilingual E5 sentence-transformer adapter."""
from __future__ import annotations
from typing import Sequence
import numpy as np

class SentenceTransformerEmbedder:
    """CPU-first multilingual E5 adapter with required query/passage prefixes."""
    def __init__(self, model_name: str = "intfloat/multilingual-e5-small") -> None:
        self.model_name = model_name
        self._model = None

    def _encode(self, texts: Sequence[str]) -> np.ndarray:
        if self._model is None:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self.model_name, device="cpu")
        vectors = self._model.encode(list(texts), convert_to_numpy=True,
            normalize_embeddings=True, show_progress_bar=False)
        return np.asarray(vectors, dtype="float32")

    def encode_documents(self, texts: Sequence[str]) -> np.ndarray:
        return self._encode([f"passage: {text}" for text in texts])

    def encode_query(self, query: str) -> np.ndarray:
        return self._encode([f"query: {query}"])
