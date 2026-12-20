import numpy as np
from typing import List, Tuple
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity as sklearn_cosine

from memory.models import Memory
from memory.embeddings import embed_text, search_similar, cosine_similarity
from config import Config


class HybridRetriever:
    def __init__(self, weights: Tuple[float, float, float] = None):
        self.weights = weights or (0.5, 0.3, 0.2)
        self._tfidf = None
        self._tfidf_matrix = None
        self._memory_texts = []

    def _build_tfidf(self, memories: List[Memory]):
        if not memories:
            self._tfidf = None
            self._tfidf_matrix = None
            self._memory_texts = []
            return
        texts = [m.text for m in memories]
        if texts == self._memory_texts:
            return
        self._tfidf = TfidfVectorizer(stop_words="english", max_features=5000)
        self._tfidf_matrix = self._tfidf.fit_transform(texts)
        self._memory_texts = texts

    def _keyword_score(self, query: str, memory_text: str) -> float:
        query_lower = query.lower()
        memory_lower = memory_text.lower()
        query_words = set(query_lower.split())
        memory_words = set(memory_lower.split())
        if not query_words:
            return 0.0
        overlap = query_words & memory_words
        return len(overlap) / len(query_words)

    def retrieve(
        self, query: str, memories: List[Memory], k: int = None, expanded_query: str = None
    ) -> List[Tuple[float, Memory]]:
        if k is None:
            k = Config.TOP_K_MEMORIES
        if not memories:
            return []

        self._build_tfidf(memories)

        query_embedding = embed_text(query)
        expanded_emb = embed_text(expanded_query) if expanded_query else None

        scored = []
        for mem in memories:
            mem_emb = np.frombuffer(mem.embedding, dtype=np.float32) if mem.embedding else None

            semantic_score = 0.0
            if mem_emb is not None:
                semantic_score = cosine_similarity(query_embedding, mem_emb)

            expanded_score = 0.0
            if expanded_emb is not None and mem_emb is not None:
                expanded_score = cosine_similarity(expanded_emb, mem_emb)

            keyword_score = self._keyword_score(query, mem.text)

            tfidf_score = 0.0
            if self._tfidf is not None and self._tfidf_matrix is not None:
                try:
                    mem_idx = self._memory_texts.index(mem.text)
                    query_vec = self._tfidf.transform([query])
                    raw = sklearn_cosine(query_vec, self._tfidf_matrix[mem_idx])[0][0]
                    tfidf_score = float(raw)
                except (ValueError, IndexError):
                    pass

            combined = (
                self.weights[0] * semantic_score
                + self.weights[1] * keyword_score
                + self.weights[2] * tfidf_score
                + 0.1 * expanded_score
            ) * (1 + 0.2 * mem.importance)

            scored.append((combined, mem))

        scored.sort(key=lambda x: x[0], reverse=True)
        return scored[:k]
