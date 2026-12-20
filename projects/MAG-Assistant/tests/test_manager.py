import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import pytest
from unittest.mock import patch, MagicMock
from memory.manager import MemoryManager
from memory.database import init_db, get_session, close_session
from config import Config


@pytest.fixture(autouse=True)
def setup_db():
    engine = MagicMock()
    init_db()
    yield
    close_session()


class TestMemoryManager:
    def test_compute_importance_high_for_personal_info(self):
        mgr = MemoryManager()
        importance = mgr.compute_importance("My name is Vikram and I live in India")
        assert importance >= 0.65

    def test_compute_importance_low_for_greeting(self):
        mgr = MemoryManager()
        importance = mgr.compute_importance("Hello")
        assert importance < 0.65

    def test_compute_importance_medium(self):
        mgr = MemoryManager()
        importance = mgr.compute_importance("I like programming")
        assert importance >= 0.0
        assert importance <= 1.0

    def test_compute_importance_caps_at_one(self):
        mgr = MemoryManager()
        importance = mgr.compute_importance("My name is John. I am a developer. I love Python. I work at Google. I live in New York. I like coffee. I never sleep. I always code. My favorite language is Python. I want to learn Rust. I need more coffee. I remember everything.")
        assert importance <= 1.0

    @patch("memory.manager.embed_text")
    @patch("memory.manager.add_to_index")
    def test_save_memory_below_threshold(self, mock_add, mock_embed):
        mock_embed.return_value = MagicMock()
        mgr = MemoryManager()
        result = mgr.save_memory(1, "Hello", importance=0.1)
        assert result is None
        mock_add.assert_not_called()
