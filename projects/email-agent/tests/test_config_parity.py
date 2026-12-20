"""The operator-facing config references must list every knob Config reads.

``.env.example`` and the README config table are deliverables, not decoration:
a knob that exists but is undocumented is a knob an operator cannot discover,
tune, or audit. This test parses ``config.py`` for the env-var reads it
performs and fails if any of them is missing from either reference.
"""

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def config_env_names():
    src = (ROOT / "config.py").read_text(encoding="utf-8")
    names = set(re.findall(r'_get_(?:int|bool|str|float)\(\s*"([A-Z_]+)"', src))
    names |= set(re.findall(r'os\.environ(?:_get)?\.get\(\s*"([A-Z_]+)"', src))
    names |= set(re.findall(r'os\.getenv\(\s*"([A-Z_]+)"', src))
    return names


class EnvReferenceParityTests(unittest.TestCase):
    def test_config_actually_reads_a_reasonable_number_of_env_vars(self):
        # A guard for the guard: if the parsing patterns above rot, the
        # parity checks would silently pass against an empty set.
        names = config_env_names()
        self.assertGreater(len(names), 20, names)
        self.assertIn("POLL_INTERVAL_SECONDS", names)

    def test_env_example_documents_every_config_env_var(self):
        example = (ROOT / ".env.example").read_text(encoding="utf-8")
        documented = set(re.findall(r"^#?\s*([A-Z_]+)=", example, re.M))
        missing = sorted(config_env_names() - documented)
        self.assertEqual(
            missing,
            [],
            f"env vars read by config.py but absent from .env.example: {missing}",
        )

    def test_readme_documents_every_config_env_var(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        missing = sorted(n for n in config_env_names() if n not in readme)
        self.assertEqual(
            missing,
            [],
            f"env vars read by config.py but absent from README.md: {missing}",
        )


if __name__ == "__main__":
    unittest.main()
