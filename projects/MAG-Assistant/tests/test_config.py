import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import pytest
from config import Config


class TestConfig:
    def test_default_values(self):
        assert hasattr(Config, "SECRET_KEY")
        assert hasattr(Config, "DATABASE_URL")
        assert hasattr(Config, "MODEL")
        assert hasattr(Config, "EMBEDDING_MODEL")
        assert hasattr(Config, "MEMORY_IMPORTANCE_THRESHOLD")
        assert hasattr(Config, "TOP_K_MEMORIES")
        assert hasattr(Config, "LLM_PROVIDER")

    def test_default_threshold(self):
        assert Config.MEMORY_IMPORTANCE_THRESHOLD == 0.65

    def test_default_top_k(self):
        assert Config.TOP_K_MEMORIES == 5
