"""Headless dashboard tests via Streamlit's AppTest.

Skipped automatically when Streamlit is not installed, so the core suite still
runs credential-free and dependency-light. A second test additionally exercises
the dashboard against an encryption-at-rest database when ``cryptography`` is
available.
"""

import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

HAS_STREAMLIT = importlib.util.find_spec("streamlit") is not None
HAS_CRYPTO = importlib.util.find_spec("cryptography") is not None


@unittest.skipUnless(HAS_STREAMLIT, "streamlit is not installed")
class DashboardTests(unittest.TestCase):
    def test_dashboard_runs_without_exception(self):
        from streamlit.testing.v1 import AppTest

        at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
        # If the script raised, Streamlit captures it here.
        self.assertFalse(at.exception, msg=[str(e) for e in at.exception])
        # Core UI elements should be present.
        self.assertTrue(at.title, "dashboard title missing")
        self.assertTrue(at.tabs, "dashboard tabs missing")
        self.assertEqual(len(at.tabs), 4)

    def test_untrusted_email_content_cannot_render_markdown(self):
        """A malicious subject/deadline must not become an image or a link.

        Streamlit renders Markdown in expander labels, captions, warnings and
        markdown blocks. ``html.escape`` alone does not stop
        ``![x](http://evil/p.png)`` from rendering as an image, which would make
        the browser fetch an attacker URL when the dashboard is opened.
        """
        from streamlit.testing.v1 import AppTest

        from database import Database, EmailRecord

        payload = "Invoice ![track](http://evil.example/t.png) [pay](http://evil.example/p)"
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            db_path = str(Path(tmp) / "dash-xss.db")
            db = Database(db_path)
            db.save_email(
                EmailRecord(
                    message_id="m-evil",
                    sender="Attacker ![x](http://evil.example/s.png)",
                    sender_email="a@evil.example",
                    subject="Subject ![s](http://evil.example/s.png)",
                    snippet="Snippet ![sn](http://evil.example/sn.png)",
                    summary="Summary text",
                    category="Important",
                    priority="important",
                    deadlines=[payload],
                    phishing_flags=["urgency_plus_link"],
                )
            )
            db.set_state("last_error", "boom ![e](http://evil.example/e.png)")
            db.close()

            saved = os.environ.get("DATABASE_PATH")
            os.environ["DATABASE_PATH"] = db_path
            try:
                at = AppTest.from_file(
                    str(ROOT / "app.py"), default_timeout=60
                ).run()
            finally:
                if saved is None:
                    os.environ.pop("DATABASE_PATH", None)
                else:
                    os.environ["DATABASE_PATH"] = saved
                try:
                    import streamlit as st

                    st.cache_resource.clear()
                except Exception:  # pragma: no cover - defensive
                    pass

        self.assertFalse(at.exception, msg=[str(e) for e in at.exception])

        # Collect every widget that interprets Markdown.
        rendered = []
        rendered += [e.label for e in at.expander]
        rendered += [c.value for c in at.caption]
        rendered += [w.value for w in at.warning]
        rendered += [e.value for e in at.error]
        rendered += [s.value for s in at.subheader]
        rendered += [m.value for m in at.markdown]
        rendered += [i.value for i in at.info]
        rendered += [s.value for s in at.success]
        blob = "\n".join(str(v) for v in rendered)

        # The payload must be present (the user still sees it)...
        self.assertIn("evil.example", blob)
        # ...but never as live Markdown: no image and no link construct.
        self.assertNotIn("![", blob, "untrusted content rendered as an image")
        self.assertNotIn("](", blob, "untrusted content rendered as a link")
        # Escaped, so it is displayed as literal characters instead.
        self.assertIn("\\!\\[", blob)

    @unittest.skipUnless(HAS_CRYPTO, "cryptography is not installed")
    def test_dashboard_renders_an_encrypted_database(self):
        from streamlit.testing.v1 import AppTest

        from database import Database, EmailRecord
        from secure_store import FieldCipher, generate_key

        keys = (
            "ENCRYPT_AT_REST",
            "EMAIL_AGENT_ENCRYPTION_KEY",
            "DATABASE_PATH",
        )
        saved = {k: os.environ.get(k) for k in keys}
        key = generate_key()  # the dashboard must use the same key to decrypt
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            db_path = str(Path(tmp) / "dash-enc.db")
            db = Database(db_path, cipher=FieldCipher(key))
            db.save_email(
                EmailRecord(
                    message_id="m1",
                    sender="Alice <alice@example.com>",
                    sender_email="alice@example.com",
                    subject="Encrypted dashboard subject",
                    summary="Encrypted dashboard summary",
                    category="Important",
                    priority="important",
                )
            )
            db.close()

            os.environ["ENCRYPT_AT_REST"] = "true"
            os.environ["EMAIL_AGENT_ENCRYPTION_KEY"] = key
            os.environ["DATABASE_PATH"] = db_path
            try:
                at = AppTest.from_file(
                    str(ROOT / "app.py"), default_timeout=60
                ).run()
            finally:
                for k, v in saved.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v
                # Streamlit caches the open Database; drop it so the SQLite
                # file is released before the temporary directory is removed.
                try:
                    import streamlit as st

                    st.cache_resource.clear()
                except Exception:  # pragma: no cover - defensive
                    pass

        self.assertFalse(at.exception, msg=[str(e) for e in at.exception])
        subheaders = " ".join(s.value for s in at.subheader)
        self.assertIn("Latest emails (1)", subheaders)
        # The decrypted (not ciphertext) content must be what the UI holds.
        self.assertNotIn("enc:v1:", subheaders)


if __name__ == "__main__":
    unittest.main()
