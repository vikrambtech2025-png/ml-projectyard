import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import pytest
import numpy as np
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, scoped_session

from memory.models import Base
from memory import database, embeddings as emb_mod
from config import Config


@pytest.fixture(autouse=True)
def setup_memory_db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine)
    orig_engine = database.engine
    orig_session = database.Session
    database.engine = engine
    database.Session = scoped_session(session_factory)
    FAISS_INDEX_FILE = Config.FAISS_INDEX_PATH
    if os.path.exists(FAISS_INDEX_FILE):
        os.remove(FAISS_INDEX_FILE)
    emb_mod._index = None
    emb_mod._id_map.clear()
    yield
    database.Session.close()
    database.engine = orig_engine
    database.Session = orig_session
    if os.path.exists(FAISS_INDEX_FILE):
        os.remove(FAISS_INDEX_FILE)
    emb_mod._index = None
    emb_mod._id_map.clear()


class TestMemoryManagerIntegration:
    def test_user_creation_and_retrieval(self):
        from memory.manager import MemoryManager
        mgr = MemoryManager()
        user = mgr.get_or_create_user("test_user")
        assert user.id is not None
        assert user.name == "test_user"
        same_user = mgr.get_or_create_user("test_user")
        assert same_user.id == user.id
        mgr.close()

    def test_save_and_retrieve_memory(self):
        from memory.manager import MemoryManager
        mgr = MemoryManager()
        user = mgr.get_or_create_user("test_user")
        mem = mgr.save_memory(user.id, "My name is John Doe")
        assert mem is not None
        assert mem.importance == 0.95
        results = mgr.retrieve_memories("What is my name?", user.id)
        assert len(results) > 0
        assert results[0][1].text == "My name is John Doe"
        mgr.close()

    def test_memory_below_threshold_not_saved(self):
        from memory.manager import MemoryManager
        mgr = MemoryManager()
        user = mgr.get_or_create_user("test_user")
        mem = mgr.save_memory(user.id, "Hello")
        assert mem is None
        mgr.close()

    def test_conversation_history(self):
        from memory.manager import MemoryManager
        mgr = MemoryManager()
        user = mgr.get_or_create_user("test_user")
        mgr.add_conversation(user.id, "user", "Hello")
        mgr.add_conversation(user.id, "assistant", "Hi there!")
        mgr.add_conversation(user.id, "user", "How are you?")
        history = mgr.get_conversation_history(user.id)
        assert len(history) == 3
        mgr.close()

    def test_important_memories_ordered(self):
        from memory.manager import MemoryManager
        mgr = MemoryManager()
        user = mgr.get_or_create_user("test_user")
        mgr.save_memory(user.id, "My name is Alice", importance=0.95)
        mgr.save_memory(user.id, "I live in Paris", importance=0.75)
        important = mgr.get_important_memories(user.id)
        assert len(important) == 2
        assert important[0].importance >= important[1].importance
        mgr.close()

    def test_different_users_isolated_memories(self):
        from memory.manager import MemoryManager
        mgr = MemoryManager()
        user1 = mgr.get_or_create_user("alice")
        user2 = mgr.get_or_create_user("bob")
        mgr.save_memory(user1.id, "My name is Alice", importance=0.95)
        mgr.save_memory(user2.id, "My name is Bob", importance=0.95)
        alice_mem = mgr.retrieve_memories("What is my name?", user1.id)
        assert "Alice" in alice_mem[0][1].text
        bob_mem = mgr.retrieve_memories("What is my name?", user2.id)
        assert "Bob" in bob_mem[0][1].text
        mgr.close()

    def test_semantic_similarity_in_retrieval(self):
        from memory.manager import MemoryManager
        mgr = MemoryManager()
        user = mgr.get_or_create_user("test_user")
        mgr.save_memory(user.id, "I love programming in Python", importance=0.80)
        mgr.save_memory(user.id, "The weather is rainy today", importance=0.40)
        results = mgr.retrieve_memories("What programming language do I like?", user.id)
        assert "Python" in results[0][1].text
        mgr.close()
