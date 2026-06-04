"""Abstract base class for vector stores."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class VectorPoint:
    """A single point to store in the vector database."""
    id: str
    vector: list[float]
    payload: dict[str, Any] = field(default_factory=dict)


@dataclass
class SearchResult:
    """A single search result from the vector database."""
    id: str
    score: float
    payload: dict[str, Any] = field(default_factory=dict)


class VectorStore(ABC):
    """Abstract interface for vector storage backends."""

    @abstractmethod
    async def create_collection(
        self, name: str, dimension: int
    ) -> None:
        """Create a collection if it doesn't exist."""
        ...

    @abstractmethod
    async def delete_collection(self, name: str) -> None:
        """Delete a collection."""
        ...

    @abstractmethod
    async def list_collections(self) -> list[str]:
        """List all collection names."""
        ...

    @abstractmethod
    async def upsert(
        self, collection: str, points: list[VectorPoint]
    ) -> None:
        """Insert or update points in a collection."""
        ...

    @abstractmethod
    async def search(
        self,
        collection: str,
        query_vector: list[float],
        limit: int = 10,
        filters: dict[str, Any] | None = None,
    ) -> list[SearchResult]:
        """Search for similar vectors."""
        ...

    @abstractmethod
    async def delete(
        self, collection: str, point_ids: list[str]
    ) -> None:
        """Delete points by ID."""
        ...

    @abstractmethod
    async def count(self, collection: str) -> int:
        """Count points in a collection."""
        ...
