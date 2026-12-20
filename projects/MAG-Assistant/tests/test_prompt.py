import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import pytest
from llm.prompt import build_prompt, extract_facts_prompt


class TestPromptBuilding:
    def test_build_prompt_contains_question(self):
        prompt = build_prompt([], [], "What is MAG?")
        assert "What is MAG?" in prompt

    def test_build_prompt_includes_memories(self):
        mock_memories = [
            (0.9, type("obj", (object,), {"text": "User likes Python"})()),
            (0.8, type("obj", (object,), {"text": "User is a developer"})()),
        ]
        prompt = build_prompt(mock_memories, [], "What do I do?")
        assert "User likes Python" in prompt
        assert "User is a developer" in prompt

    def test_build_prompt_includes_history(self):
        mock_history = [
            type("obj", (object,), {"role": "user", "message": "Hello"})(),
            type("obj", (object,), {"role": "assistant", "message": "Hi there"})(),
        ]
        prompt = build_prompt([], mock_history, "How are you?")
        assert "Hello" in prompt
        assert "Hi there" in prompt

    def test_build_prompt_empty_memories(self):
        prompt = build_prompt([], [], "Test")
        assert "No relevant memories found." in prompt

    def test_extract_facts_prompt(self):
        prompt = extract_facts_prompt("User: My name is John")
        assert "My name is John" in prompt
