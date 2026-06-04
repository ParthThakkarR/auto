"""Hybrid search combining Qdrant dense retrieval with BM25 lexical search."""

from rank_bm25 import BM25Okapi
from app.vector.base import VectorStore, SearchResult
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)

class HybridSearchEngine:
    def __init__(self, vector_store: VectorStore):
        self.vector_store = vector_store
        
    async def search(
        self,
        collection: str,
        query_text: str,
        query_vector: list[float],
        documents: dict[str, str],  # id -> text mapping for BM25
        limit: int = 10,
        filters: dict | None = None,
        alpha: float = 0.5  # Weight for dense vs sparse
    ) -> list[SearchResult]:
        """Perform hybrid search (Dense + BM25) and combine via Reciprocal Rank Fusion or weighted scores."""
        
        # 1. Dense Search
        dense_results = await self.vector_store.search(
            collection=collection,
            query_vector=query_vector,
            limit=limit,
            filters=filters
        )
        
        if not documents:
            return dense_results
            
        # 2. BM25 Lexical Search
        doc_ids = list(documents.keys())
        corpus = [documents[did].lower().split() for did in doc_ids]
        bm25 = BM25Okapi(corpus)
        
        tokenized_query = query_text.lower().split()
        bm25_scores = bm25.get_scores(tokenized_query)
        
        # Normalize BM25 scores (0-1)
        max_bm25 = max(bm25_scores) if bm25_scores.size > 0 else 1.0
        max_bm25 = max(max_bm25, 0.001)
        
        # 3. Combine Scores
        final_results = []
        
        dense_map = {r.id: r.score for r in dense_results}
        
        for idx, did in enumerate(doc_ids):
            dense_score = dense_map.get(did, 0.0)
            sparse_score = bm25_scores[idx] / max_bm25
            
            combined_score = (alpha * dense_score) + ((1 - alpha) * sparse_score)
            
            # Find the payload from dense results if it exists
            payload = {}
            for r in dense_results:
                if r.id == did:
                    payload = r.payload
                    break
                    
            final_results.append(
                SearchResult(
                    id=did,
                    score=combined_score,
                    payload=payload
                )
            )
            
        # Sort and limit
        final_results.sort(key=lambda x: x.score, reverse=True)
        return final_results[:limit]
