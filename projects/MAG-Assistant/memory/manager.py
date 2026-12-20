import numpy as np
from memory.database import get_session
from memory.models import Memory, Conversation, User
from memory.embeddings import embed_text, embed_batch, add_to_index, search_similar, cosine_similarity
from memory.retriever import HybridRetriever
from config import Config


class MemoryManager:
    def __init__(self):
        self.session = get_session()

    def close(self):
        self.session.close()

    def get_or_create_user(self, name: str = "default_user") -> User:
        user = self.session.query(User).filter_by(name=name).first()
        if not user:
            user = User(name=name)
            self.session.add(user)
            self.session.commit()
        return user

    def add_conversation(self, user_id: int, role: str, message: str):
        conv = Conversation(user_id=user_id, role=role, message=message)
        self.session.add(conv)
        self.session.commit()
        return conv

    def get_conversation_history(self, user_id: int, limit: int = 10):
        return (
            self.session.query(Conversation)
            .filter_by(user_id=user_id)
            .order_by(Conversation.timestamp.desc())
            .limit(limit)
            .all()
        )

    def compute_importance(self, text: str) -> float:
        text_lower = text.lower()

        if "my name" in text_lower:
            return 0.95

        personal_pronouns = ["i am", "i'm", "i was", "i live", "i work", "i love", "i hate"]
        for pp in personal_pronouns:
            if pp in text_lower:
                return 0.75

        keyword_score = 0.0
        important_keywords = [
            "i like", "i want", "i need",
            "remember", "important", "favorite", "never", "always",
            "born", "live", "work", "love", "hate",
        ]
        for kw in important_keywords:
            if kw in text_lower:
                keyword_score += 0.15
        keyword_score = min(keyword_score, 0.8)

        length_score = min(len(text.split()) / 20.0, 1.0)

        importance = 0.1 + 0.5 * length_score + 0.4 * keyword_score
        return round(min(importance, 1.0), 2)

    def save_memory(self, user_id: int, text: str, importance: float = None):
        if importance is None:
            importance = self.compute_importance(text)
        if importance < Config.MEMORY_IMPORTANCE_THRESHOLD:
            return None
        embedding = embed_text(text)
        memory = Memory(
            user_id=user_id,
            text=text,
            embedding=embedding.tobytes(),
            importance=importance,
        )
        self.session.add(memory)
        self.session.commit()
        add_to_index(embedding, memory.id)
        return memory

    def retrieve_memories(self, query: str, user_id: int, k: int = None, expanded_query: str = None):
        if k is None:
            k = Config.TOP_K_MEMORIES
        query_embedding = embed_text(query)
        fetch_k = k * 3
        faiss_results = search_similar(query_embedding, k=fetch_k)
        if not faiss_results:
            return []
        memory_ids = [mid for _, mid in faiss_results]
        memories = (
            self.session.query(Memory)
            .filter(Memory.id.in_(memory_ids), Memory.user_id == user_id)
            .all()
        )
        if not memories:
            return []
        retriever = HybridRetriever()
        return retriever.retrieve(query, memories, k=k, expanded_query=expanded_query)

    def get_important_memories(self, user_id: int, limit: int = 10):
        return (
            self.session.query(Memory)
            .filter_by(user_id=user_id)
            .order_by(Memory.importance.desc())
            .limit(limit)
            .all()
        )

    def get_recent_memories(self, user_id: int, limit: int = 10):
        return (
            self.session.query(Memory)
            .filter_by(user_id=user_id)
            .order_by(Memory.created_at.desc())
            .limit(limit)
            .all()
        )
