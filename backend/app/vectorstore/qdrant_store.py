import os
import uuid
import logging
from typing import List, Optional, Dict, Any
from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance, 
    VectorParams, 
    PointStruct, 
    Filter, 
    FieldCondition, 
    MatchValue, 
    MatchAny,
    PayloadSchemaType
)
from app.core.config import settings

logger = logging.getLogger("docmind.vectorstore")


class QdrantVectorStore:
    """Manages vector operations, indexing, and similarity search in Qdrant.

    Supports local embedded disk mode (./storage/qdrant) for 100% offline use,
    as well as standalone Qdrant server mode.
    """

    _instance: Optional["QdrantVectorStore"] = None
    _client: Optional[QdrantClient] = None

    def __new__(cls) -> "QdrantVectorStore":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    @property
    def collection_name(self) -> str:
        return settings.QDRANT_COLLECTION_NAME

    def get_client(self) -> QdrantClient:
        """Initializes and returns the singleton QdrantClient."""
        if self._client is None:
            if settings.QDRANT_MODE == "embedded":
                storage_path = os.path.abspath(settings.QDRANT_PATH)
                os.makedirs(storage_path, exist_ok=True)
                logger.info("Initializing embedded Qdrant on local disk at: %s", storage_path)
                self._client = QdrantClient(path=storage_path)
            else:
                logger.info("Connecting to remote Qdrant server at: %s", settings.QDRANT_URL)
                self._client = QdrantClient(url=settings.QDRANT_URL)

            self.ensure_collection()
        return self._client

    def ensure_collection(self) -> None:
        """Ensures the knowledge collection and payload search indexes exist."""
        client = self._client
        if client is None:
            return

        # Check if collection exists
        if not client.collection_exists(self.collection_name):
            logger.info(
                "Creating Qdrant collection '%s' [384-dim, Distance.COSINE]...",
                self.collection_name
            )
            client.create_collection(
                collection_name=self.collection_name,
                vectors_config=VectorParams(size=384, distance=Distance.COSINE)
            )

            # Create payload indexes for fast filtering
            try:
                client.create_payload_index(
                    collection_name=self.collection_name,
                    field_name="workspace_id",
                    field_schema=PayloadSchemaType.KEYWORD
                )
                client.create_payload_index(
                    collection_name=self.collection_name,
                    field_name="document_id",
                    field_schema=PayloadSchemaType.KEYWORD
                )
                logger.info("Created Qdrant payload keyword indexes for workspace_id and document_id.")
            except Exception as e:
                logger.warning("Payload index creation notice: %s", str(e))

    def upsert_document_chunks(
        self,
        document_id: str,
        workspace_id: str,
        chunks: List[Any],
        embeddings: List[List[float]],
        batch_size: Optional[int] = None,
    ) -> int:
        """Upserts a document's chunks and 384-dim embeddings into Qdrant in bounded batches."""
        if not chunks or not embeddings:
            return 0

        client = self.get_client()
        bs = max(1, batch_size or settings.VECTOR_UPSERT_BATCH_SIZE)
        total_upserted = 0
        points_batch: List[PointStruct] = []

        for chunk, vector in zip(chunks, embeddings):
            point_id = getattr(chunk, "qdrant_point_id", None) or str(uuid.uuid4())
            chunk_content = getattr(chunk, "content", None) or getattr(chunk, "text", "")

            payload = {
                "chunk_id": getattr(chunk, "id", point_id),
                "document_id": document_id,
                "workspace_id": workspace_id,
                "chunk_index": getattr(chunk, "chunk_index", 0),
                "page_number": getattr(chunk, "page_number", 1),
                "content": chunk_content,
                "token_count": getattr(chunk, "token_count", 0),
                "char_start": getattr(chunk, "char_start", 0),
                "char_end": getattr(chunk, "char_end", 0),
            }

            points_batch.append(
                PointStruct(
                    id=point_id,
                    vector=vector,
                    payload=payload,
                )
            )
            if len(points_batch) >= bs:
                client.upsert(
                    collection_name=self.collection_name,
                    points=points_batch,
                    wait=True,
                )
                total_upserted += len(points_batch)
                points_batch.clear()

        if points_batch:
            client.upsert(
                collection_name=self.collection_name,
                points=points_batch,
                wait=True,
            )
            total_upserted += len(points_batch)

        logger.info(
            "Upserted %d vector points for doc '%s' into workspace '%s' (batch_size=%d).",
            total_upserted,
            document_id,
            workspace_id,
            bs,
        )
        return total_upserted

    def search(
        self,
        query_vector: List[float],
        workspace_id: str,
        document_ids: Optional[List[str]] = None,
        top_k: int = 5,
        score_threshold: Optional[float] = None
    ) -> List[Dict[str, Any]]:
        """Executes a dense cosine similarity search in Qdrant with strict workspace isolation

        and optional document-level filtering.
        """
        client = self.get_client()

        # Strict workspace isolation filter
        must_conditions = [
            FieldCondition(key="workspace_id", match=MatchValue(value=workspace_id))
        ]

        # Optional document scope filtering
        if document_ids and len(document_ids) > 0:
            must_conditions.append(
                FieldCondition(key="document_id", match=MatchAny(any=document_ids))
            )

        search_filter = Filter(must=must_conditions)

        # Use query_points (or search fallback)
        try:
            results = client.query_points(
                collection_name=self.collection_name,
                query=query_vector,
                query_filter=search_filter,
                limit=top_k,
                score_threshold=score_threshold
            )
            raw_hits = results.points
        except Exception:
            # Fallback for older client versions
            raw_hits = client.search(
                collection_name=self.collection_name,
                query_vector=query_vector,
                query_filter=search_filter,
                limit=top_k,
                score_threshold=score_threshold
            )

        output: List[Dict[str, Any]] = []
        for hit in raw_hits:
            payload = hit.payload or {}
            output.append({
                "point_id": str(hit.id),
                "score": float(hit.score),
                "chunk_id": payload.get("chunk_id", str(hit.id)),
                "document_id": payload.get("document_id", ""),
                "workspace_id": payload.get("workspace_id", ""),
                "chunk_index": payload.get("chunk_index", 0),
                "page_number": payload.get("page_number", 1),
                "content": payload.get("content", ""),
                "token_count": payload.get("token_count", 0),
                "char_start": payload.get("char_start", 0),
                "char_end": payload.get("char_end", 0),
            })

        return output

    def delete_document_vectors(self, document_id: str, workspace_id: str) -> None:
        """Deletes all vector points associated with a specific document."""
        client = self.get_client()
        delete_filter = Filter(
            must=[
                FieldCondition(key="workspace_id", match=MatchValue(value=workspace_id)),
                FieldCondition(key="document_id", match=MatchValue(value=document_id))
            ]
        )
        client.delete(
            collection_name=self.collection_name,
            points_selector=delete_filter,
            wait=True
        )
        logger.info("Deleted vector points for doc '%s' from Qdrant.", document_id)

    def delete_workspace_vectors(self, workspace_id: str) -> None:
        """Deletes all vector points belonging to an entire workspace."""
        client = self.get_client()
        delete_filter = Filter(
            must=[
                FieldCondition(key="workspace_id", match=MatchValue(value=workspace_id))
            ]
        )
        client.delete(
            collection_name=self.collection_name,
            points_selector=delete_filter,
            wait=True
        )
        logger.info("Deleted all vector points for workspace '%s' from Qdrant.", workspace_id)

    def count_vectors(self, workspace_id: Optional[str] = None) -> int:
        """Counts indexed vector points, optionally filtered by workspace."""
        client = self.get_client()
        count_filter = None
        if workspace_id:
            count_filter = Filter(
                must=[FieldCondition(key="workspace_id", match=MatchValue(value=workspace_id))]
            )
        result = client.count(collection_name=self.collection_name, count_filter=count_filter)
        return result.count


# Global singleton instance
qdrant_store = QdrantVectorStore()
