import os
import sys

import gradio as gr
import joblib
import pandas as pd

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(BASE, "src"))

from config import DATA_DIR, MODEL_DIR  # noqa: E402
from model_registry import load_model  # noqa: E402

CACHE = {}
N_CLUSTERS = int(os.environ.get("N_CLUSTERS", "3"))


def _first_csv():
    if not os.path.isdir(DATA_DIR):
        return None
    for f in sorted(os.listdir(DATA_DIR)):
        if f.endswith(".csv"):
            return os.path.join(DATA_DIR, f)
    return None


def _dataset():
    if "ds" in CACHE:
        return CACHE["ds"]
    path = _first_csv()
    if path is None:
        return None
    df = pd.read_csv(path).replace([float("inf"), float("-inf")], float("nan")).dropna().reset_index(drop=True)
    numeric = df.select_dtypes(include="number")
    if numeric.shape[1] < 2:
        return None
    data = {"df": numeric, "columns": numeric.columns.tolist()}
    CACHE["ds"] = data
    return data


def _model():
    if "model" in CACHE:
        return CACHE["model"]
    model = load_model()
    if model is None:
        from sklearn.cluster import KMeans
        ds = _dataset()
        if ds is None:
            return None
        model = KMeans(n_clusters=N_CLUSTERS, random_state=42, n_init=10)
        model.fit(ds["df"])
        os.makedirs(MODEL_DIR, exist_ok=True)
        joblib.dump(model, os.path.join(MODEL_DIR, "baseline.joblib"))
    CACHE["model"] = model
    return model


def _inputs():
    ds = _dataset()
    if ds is None:
        return [gr.Number(label="feature_0"), gr.Number(label="feature_1")]
    inputs = []
    for col in ds["columns"]:
        lo = float(ds["df"][col].min())
        hi = float(ds["df"][col].max())
        val = float(ds["df"][col].median())
        inputs.append(gr.Slider(minimum=lo, maximum=hi, value=val, label=col))
    return inputs


def predict_cluster(*values):
    model = _model()
    ds = _dataset()
    if model is None or ds is None:
        return "No data/model available. Run `python scripts/fetch_data.py` then `python scripts/train.py`."
    import numpy as np
    row = pd.DataFrame([list(values)], columns=ds["columns"])
    label = int(model.predict(row)[0])
    return f"Assigned to cluster {label}"


title = "Mall_customer_segmentation_using_clustering"
description = "Production Gradio app for the Mall_customer_segmentation_using_clustering clustering model."
demo = gr.Interface(
    fn=predict_cluster,
    inputs=_inputs(),
    outputs=gr.Textbox(label="Cluster"),
    title=title,
    description=description,
)

if __name__ == "__main__":
    demo.launch()
