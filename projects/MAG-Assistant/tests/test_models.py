import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from memory.models import Base, User, Conversation, Memory


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()


class TestUserModel:
    def test_create_user(self, db_session):
        user = User(name="test_user")
        db_session.add(user)
        db_session.commit()
        assert user.id is not None
        assert user.name == "test_user"

    def test_user_to_dict(self, db_session):
        user = User(name="vikram")
        db_session.add(user)
        db_session.commit()
        d = user.to_dict()
        assert d["name"] == "vikram"
        assert "id" in d
        assert "created_at" in d


class TestConversationModel:
    def test_create_conversation(self, db_session):
        user = User(name="test")
        db_session.add(user)
        db_session.commit()
        conv = Conversation(user_id=user.id, role="user", message="Hello")
        db_session.add(conv)
        db_session.commit()
        assert conv.id is not None
        assert conv.role == "user"

    def test_conversation_to_dict(self, db_session):
        user = User(name="test")
        db_session.add(user)
        db_session.commit()
        conv = Conversation(user_id=user.id, role="assistant", message="Hi there")
        db_session.add(conv)
        db_session.commit()
        d = conv.to_dict()
        assert d["role"] == "assistant"
        assert d["message"] == "Hi there"


class TestMemoryModel:
    def test_create_memory(self, db_session):
        user = User(name="test")
        db_session.add(user)
        db_session.commit()
        mem = Memory(user_id=user.id, text="Important fact", importance=0.9)
        db_session.add(mem)
        db_session.commit()
        assert mem.id is not None
        assert mem.importance == 0.9

    def test_memory_to_dict(self, db_session):
        user = User(name="test")
        db_session.add(user)
        db_session.commit()
        mem = Memory(user_id=user.id, text="My name is Vikram", importance=0.95)
        db_session.add(mem)
        db_session.commit()
        d = mem.to_dict()
        assert d["text"] == "My name is Vikram"
        assert d["importance"] == 0.95
