import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import numpy as np
import pytest
from memory.embeddings import embed_text, embed_batch, cosine_similarity


class TestEmbeddings:
    def test_embed_text_returns_numpy_array(self):
        result = embed_text("Hello, world!")
        assert isinstance(result, np.ndarray)
        assert result.dtype == np.float32 or result.dtype == np.float64

    def test_embed_text_not_empty(self):
        result = embed_text("Test message")
        assert len(result) > 0

    def test_embed_batch(self):
        texts = ["Hello", "World", "Test"]
        results = embed_batch(texts)
        assert len(results) == 3
        assert all(isinstance(r, np.ndarray) for r in results)

    def test_cosine_similarity_identical(self):
        a = np.array([1.0, 0.0, 0.0])
        b = np.array([1.0, 0.0, 0.0])
        sim = cosine_similarity(a, b)
        assert abs(sim - 1.0) < 1e-6

    def test_cosine_similarity_orthogonal(self):
        a = np.array([1.0, 0.0])
        b = np.array([0.0, 1.0])
        sim = cosine_similarity(a, b)
        assert abs(sim) < 1e-6

    def test_cosine_similarity_opposite(self):
        a = np.array([1.0, 0.0])
        b = np.array([-1.0, 0.0])
        sim = cosine_similarity(a, b)
        assert abs(sim - (-1.0)) < 1e-6

    def test_similar_sentences_have_higher_similarity(self):
        emb1 = embed_text("I like programming in Python")
        emb2 = embed_text("I enjoy coding with Python")
        emb3 = embed_text("The weather is nice today")
        sim_similar = cosine_similarity(emb1, emb2)
        sim_different = cosine_similarity(emb1, emb3)
        assert sim_similar > sim_different
