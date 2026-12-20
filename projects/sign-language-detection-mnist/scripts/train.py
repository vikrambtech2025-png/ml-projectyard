import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BASE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "src"))

from model_registry import find_models  # noqa: E402

if find_models():
    print("Saved model already present; skipping baseline training.")
    sys.exit(0)

data_dir = os.path.join(ROOT, "data")
subdirs = [d for d in os.listdir(data_dir) if os.path.isdir(os.path.join(data_dir, d))] if os.path.isdir(data_dir) else []
if len(subdirs) < 2:
    raise SystemExit("Expected data/<class_label>/*.image layout to train a baseline. Place exported model in models/ instead.")

import joblib  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402

SIZE = 32
MAX_PER_CLASS = 200


def _load(label):
    feats, targets = [], []
    folder = os.path.join(data_dir, label)
    files = [f for f in os.listdir(folder) if f.lower().endswith((".jpg", ".jpeg", ".png"))][:MAX_PER_CLASS]
    for f in files:
        img = Image.open(os.path.join(folder, f)).convert("L").resize((SIZE, SIZE))
        feats.append(np.asarray(img, dtype=np.float32).ravel() / 255.0)
        targets.append(label)
    return feats, targets


X, y = [], []
for label in subdirs:
    fx, fy = _load(label)
    X.extend(fx)
    y.extend(fy)

X = np.asarray(X)
clf = LogisticRegression(max_iter=1000)
clf.fit(X, y)
os.makedirs(os.path.join(ROOT, "models"), exist_ok=True)
joblib.dump(clf, os.path.join(ROOT, "models", "baseline.joblib"))
print(f"Baseline trained on {len(X)} samples over {len(subdirs)} classes and saved to models/.")
