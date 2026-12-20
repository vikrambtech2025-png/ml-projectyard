import numpy as np
import faiss
import os
from sentence_transformers import SentenceTransformer
from config import Config


_model = None
_index = None
_id_map = []


def get_model():
    global _model
    if _model is None:
        _model = SentenceTransformer(Config.EMBEDDING_MODEL)
    return _model


def get_index():
    global _index
    if _index is None:
        index_path = Config.FAISS_INDEX_PATH
        os.makedirs(os.path.dirname(index_path), exist_ok=True)
        dim = get_model().get_embedding_dimension()
        if os.path.exists(index_path):
            _index = faiss.read_index(index_path)
        else:
            _index = faiss.IndexFlatL2(dim)
    return _index


def save_index():
    index_path = Config.FAISS_INDEX_PATH
    os.makedirs(os.path.dirname(index_path), exist_ok=True)
    faiss.write_index(get_index(), index_path)


def embed_text(text: str) -> np.ndarray:
    model = get_model()
    return model.encode(text, normalize_embeddings=True)


def embed_batch(texts: list[str]) -> np.ndarray:
    model = get_model()
    return model.encode(texts, normalize_embeddings=True)


def add_to_index(embedding: np.ndarray, memory_id: int):
    index = get_index()
    vec = np.expand_dims(embedding, axis=0).astype(np.float32)
    index.add(vec)
    _id_map.append(memory_id)
    save_index()


def search_similar(query_embedding: np.ndarray, k: int = 5):
    index = get_index()
    if index.ntotal == 0:
        return []
    if k > index.ntotal:
        k = index.ntotal
    vec = np.expand_dims(query_embedding, axis=0).astype(np.float32)
    distances, indices = index.search(vec, k)
    results = []
    for dist, idx in zip(distances[0], indices[0]):
        if idx >= 0 and idx < len(_id_map):
            results.append((float(dist), _id_map[idx]))
    return results


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-10))


def ensure_loaded():
    get_model()
    get_index()
