"""Qdrant storage - collection creation, upsert and search.

Configuration comes from the environment (QDRANT_URL, QDRANT_COLLECTION,
EMBED_DIM) so the same code serves local Qdrant, a cloud cluster, or any
embedding dimension.
"""
import os

from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

COLLECTION = os.environ.get("QDRANT_COLLECTION", "docs")


class QdrantStorage:
    def __init__(self, url=None, collection=None, dim=None):
        self.client = QdrantClient(
            url=url or os.environ.get("QDRANT_URL", "http://localhost:6333"),
            timeout=30,
        )
        self.collection_name = collection or COLLECTION
        self.dim = dim or int(os.environ.get("EMBED_DIM", "3072"))
        if not self.client.collection_exists(self.collection_name):
            self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config=VectorParams(size=self.dim, distance=Distance.COSINE),
            )

    def upsert(self, ids, vector, payload):
        points = [
            PointStruct(id=ids[i], vector=vector[i], payload=payload[i])
            for i in range(len(ids))
        ]
        self.client.upsert(self.collection_name, points=points)

    def search(self, query_vector, top_k=5):
        res = self.client.query_points(
            collection_name=self.collection_name,
            query=query_vector,
            with_payload=True,
            limit=top_k,
        )
        contexts = []
        sources = set()
        pages = []
        for r in res.points:
            payload = getattr(r, "payload", None) or {}
            text = payload.get("chunk", "")
            if text:
                contexts.append(text)
                sources.add(payload.get("source_id", ""))
                pages.append(str(payload.get("page", "")))
        return {"context": contexts, "sources": list(sources), "pages": pages}