import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BASE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "src"))

import app  # noqa: E402

model = app._model()
if model is None:
    raise SystemExit("No dataset/model available. Run `python scripts/fetch_data.py` first.")
print("Baseline model trained and cached in models/.")
