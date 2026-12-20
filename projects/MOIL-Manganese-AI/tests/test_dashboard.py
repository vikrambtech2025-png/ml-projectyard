"""Exercise every Streamlit page via AppTest to catch runtime errors.

Uploads the template CSVs as "user data" so that page outputs are produced
from uploaded datasets (mirroring the real user flow).
"""

import io
import os
import sys
import warnings

warnings.filterwarnings("ignore")
sys.path.insert(0, r"D:\AI-Projects\MANGANESE ORE")

from streamlit.testing.v1 import AppTest

ROOT = r"D:\AI-Projects\MANGANESE ORE"
TEMPLATES = os.path.join(ROOT, "data", "templates")
PAGES = [
    "📊 Overview",
    "🗺️ Reserve Map",
    "⛏️ Production",
    "⚠️ Risk & Recommendations",
    "🤖 Model Playground",
    "⚙️ Data Management",
]


def _bytes(path):
    with open(path, "rb") as f:
        return f.read()


def upload_samples(at):
    """Load template CSVs into the sidebar file uploaders."""
    at.file_uploader(key="geo_up").upload(
        "geological_template.csv", _bytes(os.path.join(TEMPLATES, "geological_template.csv")), "text/csv"
    )
    at.file_uploader(key="prod_up").upload(
        "production_template.csv", _bytes(os.path.join(TEMPLATES, "production_template.csv")), "text/csv"
    )
    at.file_uploader(key="equip_up").upload(
        "equipment_template.csv", _bytes(os.path.join(TEMPLATES, "equipment_template.csv")), "text/csv"
    )
    at.run()


def main():
    failures = 0
    checked = 0
    for page in PAGES:
        at = AppTest.from_file("streamlit_app/app.py", default_timeout=300)
        at.run()
        upload_samples(at)
        if at.radio and len(at.radio) > 0:
            at.radio[0].set_value(page)
        at.run()
        checked += 1
        errs = list(at.exception)
        if errs:
            failures += 1
            for e in errs:
                print(f"[{page}] EXC: {e.value}")
        else:
            print(f"[{page}] OK")

    print(f"\nPages checked: {checked}, Failures: {failures}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
