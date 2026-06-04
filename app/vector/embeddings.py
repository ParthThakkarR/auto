"""BGE embedding model wrapper using sentence-transformers.

Uses BAAI/bge-small-en-v1.5 (384 dimensions) by default.
BGE models outperform MiniLM on retrieval tasks.
"""

from __future__ import annotations

import numpy as np
from functools import lru_cache

from app.infrastructure.logging import get_logger
from app.infrastructure.cache import embedding_cache

logger = get_logger(__name__)


class EmbeddingService:
    """Generate embeddings using BGE sentence-transformers model."""

    def __init__(self, model_name: str = "BAAI/bge-small-en-v1.5"):
        self.model_name = model_name
        self._model = None
        self._dimension = 384  # BGE-small default

    def _load_model(self):
        """Lazy-load the model on first use."""
        if self._model is None:
            logger.info("loading_embedding_model", model=self.model_name)
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self.model_name)
            self._dimension = self._model.get_sentence_embedding_dimension()
            logger.info(
                "embedding_model_loaded",
                model=self.model_name,
                dimension=self._dimension,
            )

    @property
    def dimension(self) -> int:
        """Return embedding dimension."""
        self._load_model()
        return self._dimension

    def embed_text(self, text: str) -> list[float]:
        """Generate embedding for a single text.

        BGE models benefit from prepending 'Represent this sentence: '
        for better retrieval performance.
        """
        self._load_model()

        # Check cache
        cached = embedding_cache.get(f"emb:{text[:100]}")
        if cached is not None:
            return cached

        # BGE instruction prefix for queries
        prefixed = f"Represent this sentence: {text}"
        embedding = self._model.encode(prefixed, normalize_embeddings=True)
        result = embedding.tolist()

        # Cache the result
        embedding_cache.set(f"emb:{text[:100]}", result)
        return result

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Generate embeddings for multiple texts in batch."""
        self._load_model()

        prefixed = [f"Represent this sentence: {t}" for t in texts]
        embeddings = self._model.encode(prefixed, normalize_embeddings=True)
        return embeddings.tolist()

    def embed_document(self, text: str) -> list[float]:
        """Generate embedding for a document (no query prefix).

        Use this for indexing documents (resumes, JDs).
        Use embed_text() for queries.
        """
        self._load_model()
        embedding = self._model.encode(text, normalize_embeddings=True)
        return embedding.tolist()

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Generate embeddings for multiple documents in batch."""
        self._load_model()
        embeddings = self._model.encode(texts, normalize_embeddings=True)
        return embeddings.tolist()

    def similarity(self, vec_a: list[float], vec_b: list[float]) -> float:
        """Calculate cosine similarity between two vectors."""
        a = np.array(vec_a)
        b = np.array(vec_b)
        return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-8))


@lru_cache()
def get_embedding_service(model_name: str = "BAAI/bge-small-en-v1.5") -> EmbeddingService:
    """Cached singleton for embedding service."""
    return EmbeddingService(model_name)
