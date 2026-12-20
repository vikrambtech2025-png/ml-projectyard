import os
import sys

import gradio as gr
import joblib
import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(BASE, "src"))

from config import DATA_DIR, MODEL_DIR  # noqa: E402
from model_registry import load_model  # noqa: E402

CACHE = {}
TARGET_INDEX = int(os.environ.get("TARGET_INDEX", "-1"))


def _first_csv():
    if not os.path.isdir(DATA_DIR):
        return None
    for f in sorted(os.listdir(DATA_DIR)):
        if f.endswith(".csv"):
            return os.path.join(DATA_DIR, f)
    return None


def _series():
    if "ts" in CACHE:
        return CACHE["ts"]
    path = _first_csv()
    if path is None:
        return None
    df = pd.read_csv(path)
    numeric = df.select_dtypes(include=[np.number])
    if numeric.shape[1] == 0:
        return None
    y = numeric.iloc[:, TARGET_INDEX].astype(float)
    data = {"y": y.reset_index(drop=True), "name": numeric.columns[TARGET_INDEX]}
    CACHE["ts"] = data
    return data


def _model():
    if "model" in CACHE:
        return CACHE["model"]
    model = load_model()
    if model is None:
        from sklearn.linear_model import LinearRegression
        ts = _series()
        if ts is None:
            return None
        X = np.arange(len(ts["y"])).reshape(-1, 1)
        model = LinearRegression()
        model.fit(X, ts["y"].values)
        os.makedirs(MODEL_DIR, exist_ok=True)
        joblib.dump(model, os.path.join(MODEL_DIR, "baseline.joblib"))
    CACHE["model"] = model
    return model


def forecast(steps):
    model = _model()
    ts = _series()
    if model is None or ts is None:
        return None, "No data/model available. Run `python scripts/fetch_data.py` then `python scripts/train.py`."
    steps = max(1, int(steps))
    n = len(ts["y"])
    future_x = np.arange(n, n + steps).reshape(-1, 1)
    future = model.predict(future_x)
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.plot(range(n), ts["y"].values, label="history")
    ax.plot(range(n, n + steps), future, marker="o", label="forecast")
    ax.set_xlabel("step")
    ax.set_ylabel(ts["name"])
    ax.set_title("Forecast")
    ax.legend()
    text = "Forecast: " + ", ".join(f"{v:,.2f}" for v in future)
    return fig, text


title = "Traffic Forecasting - Time series Analysis"
description = "Production Gradio app for the Traffic Forecasting - Time series Analysis time series model. Forecast future values from the project dataset."
demo = gr.Interface(
    fn=forecast,
    inputs=gr.Slider(minimum=1, maximum=60, value=10, step=1, label="Steps ahead"),
    outputs=[gr.Plot(label="Forecast chart"), gr.Textbox(label="Forecast values")],
    title=title,
    description=description,
)

if __name__ == "__main__":
    demo.launch()
