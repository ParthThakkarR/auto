"""Qdrant vector store implementation."""

from __future__ import annotations

from typing import Any
import uuid

from app.vector.base import VectorStore, VectorPoint, SearchResult
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)


class QdrantStore(VectorStore):
    """Qdrant vector database implementation."""

    def __init__(self, url: str = "http://localhost:6333"):
        from qdrant_client import AsyncQdrantClient
        self.client = AsyncQdrantClient(url=url)
        self.url = url
        logger.info("qdrant_store_initialized", url=url)

    async def create_collection(self, name: str, dimension: int) -> None:
        from qdrant_client.models import Distance, VectorParams

        collections = await self.client.get_collections()
        existing = [c.name for c in collections.collections]

        if name not in existing:
            await self.client.create_collection(
                collection_name=name,
                vectors_config=VectorParams(
                    size=dimension,
                    distance=Distance.COSINE,
                ),
            )
            logger.info("qdrant_collection_created", name=name, dimension=dimension)
        else:
            logger.debug("qdrant_collection_exists", name=name)

    async def delete_collection(self, name: str) -> None:
        await self.client.delete_collection(collection_name=name)
        logger.info("qdrant_collection_deleted", name=name)

    async def list_collections(self) -> list[str]:
        collections = await self.client.get_collections()
        return [c.name for c in collections.collections]

    async def upsert(self, collection: str, points: list[VectorPoint]) -> None:
        from qdrant_client.models import PointStruct

        qdrant_points = [
            PointStruct(
                id=p.id if isinstance(p.id, int) else str(uuid.UUID(p.id)) if len(p.id) == 36 else hash(p.id) % (10**18),
                vector=p.vector,
                payload=p.payload,
            )
            for p in points
        ]

        await self.client.upsert(
            collection_name=collection,
            points=qdrant_points,
        )
        logger.debug("qdrant_upserted", collection=collection, count=len(points))

    async def search(
        self,
        collection: str,
        query_vector: list[float],
        limit: int = 10,
        filters: dict[str, Any] | None = None,
    ) -> list[SearchResult]:
        from qdrant_client.models import Filter, FieldCondition, MatchValue

        qdrant_filter = None
        if filters:
            conditions = []
            for key, value in filters.items():
                conditions.append(
                    FieldCondition(key=key, match=MatchValue(value=value))
                )
            qdrant_filter = Filter(must=conditions)

        results = await self.client.search(
            collection_name=collection,
            query_vector=query_vector,
            limit=limit,
            query_filter=qdrant_filter,
        )

        return [
            SearchResult(
                id=str(r.id),
                score=r.score,
                payload=r.payload or {},
            )
            for r in results
        ]

    async def delete(self, collection: str, point_ids: list[str]) -> None:
        from qdrant_client.models import PointIdsList

        await self.client.delete(
            collection_name=collection,
            points_selector=PointIdsList(points=[int(pid) if pid.isdigit() else pid for pid in point_ids]),
        )
        logger.debug("qdrant_deleted", collection=collection, count=len(point_ids))

    async def count(self, collection: str) -> int:
        info = await self.client.get_collection(collection_name=collection)
        return info.points_count or 0
