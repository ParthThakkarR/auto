"""In-memory vector store implementation for fallback when Docker/Qdrant is not available."""

from __future__ import annotations

from typing import Any
import uuid

import numpy as np

from app.vector.base import VectorStore, VectorPoint, SearchResult
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)


class MemoryStore(VectorStore):
    """Simple in-memory vector database using numpy for cosine similarity."""

    def __init__(self):
        self.collections: dict[str, dict[str, VectorPoint]] = {}
        logger.info("memory_store_initialized")

    async def create_collection(self, name: str, dimension: int) -> None:
        if name not in self.collections:
            self.collections[name] = {}
            logger.info("memory_collection_created", name=name, dimension=dimension)

    async def delete_collection(self, name: str) -> None:
        if name in self.collections:
            del self.collections[name]
            logger.info("memory_collection_deleted", name=name)

    async def list_collections(self) -> list[str]:
        return list(self.collections.keys())

    async def upsert(self, collection: str, points: list[VectorPoint]) -> None:
        if collection not in self.collections:
            self.collections[collection] = {}
            
        for point in points:
            # ensure string id
            pid = str(point.id) if not isinstance(point.id, str) else point.id
            self.collections[collection][pid] = point
            
        logger.debug("memory_upserted", collection=collection, count=len(points))

    async def search(
        self,
        collection: str,
        query_vector: list[float],
        limit: int = 10,
        filters: dict[str, Any] | None = None,
    ) -> list[SearchResult]:
        if collection not in self.collections or not self.collections[collection]:
            return []

        q_vec = np.array(query_vector)
        results = []
        
        for pid, point in self.collections[collection].items():
            # Apply exact match filters if any
            if filters:
                skip = False
                for k, v in filters.items():
                    if point.payload.get(k) != v:
                        skip = True
                        break
                if skip:
                    continue
            
            p_vec = np.array(point.vector)
            # Cosine similarity
            norm_q = np.linalg.norm(q_vec)
            norm_p = np.linalg.norm(p_vec)
            
            if norm_q == 0 or norm_p == 0:
                score = 0.0
            else:
                score = float(np.dot(q_vec, p_vec) / (norm_q * norm_p))
                
            results.append(SearchResult(id=pid, score=score, payload=point.payload))
            
        # Sort by score descending
        results.sort(key=lambda x: x.score, reverse=True)
        return results[:limit]

    async def delete(self, collection: str, point_ids: list[str]) -> None:
        if collection not in self.collections:
            return
            
        for pid in point_ids:
            str_id = str(pid)
            if str_id in self.collections[collection]:
                del self.collections[collection][str_id]
                
        logger.debug("memory_deleted", collection=collection, count=len(point_ids))

    async def count(self, collection: str) -> int:
        if collection not in self.collections:
            return 0
        return len(self.collections[collection])
