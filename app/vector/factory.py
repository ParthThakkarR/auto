"""Vector store factory — auto-detect and instantiate the configured backend."""

from __future__ import annotations

from functools import lru_cache

from app.config import Settings
from app.vector.base import VectorStore
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)


def create_vector_store(settings: Settings) -> VectorStore:
    """Create vector store based on configuration.

    Tries Qdrant first if configured, falls back to ChromaDB.
    """
    if settings.VECTOR_DB == "qdrant":
        try:
            from app.vector.qdrant_store import QdrantStore
            store = QdrantStore(url=settings.QDRANT_URL)
            logger.info("vector_store_created", backend="qdrant", url=settings.QDRANT_URL)
            return store
        except Exception as e:
            logger.warning(
                "qdrant_unavailable_falling_back",
                error=str(e),
                fallback="memory",
            )

    if settings.VECTOR_DB == "chroma":
        try:
            from app.vector.chroma_store import ChromaStore
            store = ChromaStore(persist_dir=settings.CHROMA_PERSIST_DIR)
            logger.info("vector_store_created", backend="chroma", path=settings.CHROMA_PERSIST_DIR)
            return store
        except Exception as e:
            logger.warning("chroma_unavailable_falling_back", error=str(e), fallback="memory")

    # Default / fallback: MemoryStore
    from app.vector.memory_store import MemoryStore
    store = MemoryStore()
    logger.info("vector_store_created", backend="memory")
    return store


async def init_collections(store: VectorStore, dimension: int = 384) -> None:
    """Create all required collections in the vector store."""
    collections = [
        "resumes",
        "job_descriptions",
        "applications",
        "recruiter_messages",
    ]
    for name in collections:
        await store.create_collection(name, dimension)
        logger.info("vector_collection_initialized", name=name)
