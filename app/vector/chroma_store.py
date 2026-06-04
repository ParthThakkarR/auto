"""ChromaDB vector store implementation — local fallback."""

from __future__ import annotations

from typing import Any

from app.vector.base import VectorStore, VectorPoint, SearchResult
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)


class ChromaStore(VectorStore):
    """ChromaDB vector store — runs in-process, zero external deps."""

    def __init__(self, persist_dir: str = "./chroma_data"):
        import chromadb
        self.client = chromadb.PersistentClient(path=persist_dir)
        self.persist_dir = persist_dir
        self._collections: dict[str, Any] = {}
        logger.info("chroma_store_initialized", persist_dir=persist_dir)

    async def create_collection(self, name: str, dimension: int) -> None:
        collection = self.client.get_or_create_collection(
            name=name,
            metadata={"hnsw:space": "cosine"},
        )
        self._collections[name] = collection
        logger.info("chroma_collection_created", name=name)

    async def delete_collection(self, name: str) -> None:
        self.client.delete_collection(name=name)
        self._collections.pop(name, None)
        logger.info("chroma_collection_deleted", name=name)

    async def list_collections(self) -> list[str]:
        return [c.name for c in self.client.list_collections()]

    def _get_collection(self, name: str):
        if name not in self._collections:
            self._collections[name] = self.client.get_or_create_collection(
                name=name,
                metadata={"hnsw:space": "cosine"},
            )
        return self._collections[name]

    async def upsert(self, collection: str, points: list[VectorPoint]) -> None:
        col = self._get_collection(collection)
        col.upsert(
            ids=[p.id for p in points],
            embeddings=[p.vector for p in points],
            metadatas=[p.payload for p in points],
        )
        logger.debug("chroma_upserted", collection=collection, count=len(points))

    async def search(
        self,
        collection: str,
        query_vector: list[float],
        limit: int = 10,
        filters: dict[str, Any] | None = None,
    ) -> list[SearchResult]:
        col = self._get_collection(collection)

        where = None
        if filters:
            # ChromaDB uses {"field": {"$eq": value}} syntax
            conditions = {k: {"$eq": v} for k, v in filters.items()}
            if len(conditions) == 1:
                where = conditions
            else:
                where = {"$and": [{k: v} for k, v in conditions.items()]}

        results = col.query(
            query_embeddings=[query_vector],
            n_results=limit,
            where=where,
        )

        search_results = []
        if results["ids"] and results["ids"][0]:
            ids = results["ids"][0]
            distances = results["distances"][0] if results.get("distances") else [0.0] * len(ids)
            metadatas = results["metadatas"][0] if results.get("metadatas") else [{}] * len(ids)

            for i, id_ in enumerate(ids):
                # ChromaDB returns distances, convert to similarity scores
                score = 1.0 - distances[i] if distances[i] else 0.0
                search_results.append(
                    SearchResult(
                        id=id_,
                        score=score,
                        payload=metadatas[i] or {},
                    )
                )

        return search_results

    async def delete(self, collection: str, point_ids: list[str]) -> None:
        col = self._get_collection(collection)
        col.delete(ids=point_ids)
        logger.debug("chroma_deleted", collection=collection, count=len(point_ids))

    async def count(self, collection: str) -> int:
        col = self._get_collection(collection)
        return col.count()
