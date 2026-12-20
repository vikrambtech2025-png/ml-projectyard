import os
import sys

import gradio as gr
import joblib
import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(BASE, "src"))

from config import DATA_DIR, MODEL_DIR  # noqa: E402
from io_utils import read_csv_safe  # noqa: E402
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


def _encode(col):
    codes, uniques = pd.factorize(col.astype(str))
    return codes, uniques


def _dataset():
    if "ds" in CACHE:
        return CACHE["ds"]
    path = _first_csv()
    if path is None:
        return None
    df = read_csv_safe(path).replace([np.inf, -np.inf], np.nan).dropna().reset_index(drop=True)
    if df.shape[1] < 2:
        return None
    target_col = df.columns[TARGET_INDEX]
    x_df = df.drop(columns=[target_col])
    encoders = {}
    for col in x_df.columns:
        if not pd.api.types.is_numeric_dtype(x_df[col]):
            encoders[col], _ = pd.factorize(x_df[col].astype(str))
            x_df[col] = encoders[col]
    y_codes, y_uniques = _encode(df[target_col])
    data = {"x_df": x_df, "y": y_codes, "target_col": target_col, "y_uniques": y_uniques, "encoders": encoders}
    CACHE["ds"] = data
    return data


def _model():
    if "model" in CACHE:
        return CACHE["model"]
    model = load_model()
    if model is None:
        from sklearn.ensemble import RandomForestClassifier
        ds = _dataset()
        if ds is None:
            return None
        model = RandomForestClassifier(n_estimators=100, random_state=42)
        model.fit(ds["x_df"], ds["y"])
        os.makedirs(MODEL_DIR, exist_ok=True)
        joblib.dump(model, os.path.join(MODEL_DIR, "baseline.joblib"))
    CACHE["model"] = model
    return model


def _inputs():
    ds = _dataset()
    if ds is None:
        return [gr.Number(label="feature_0"), gr.Number(label="feature_1")]
    inputs = []
    for col in ds["x_df"].columns:
        if ds["encoders"].get(col) is not None:
            _, uniques = pd.factorize(ds["x_df"][col].astype(str))
            inputs.append(gr.Dropdown(choices=sorted(set(uniques.tolist())), label=col))
        else:
            lo = float(ds["x_df"][col].min())
            hi = float(ds["x_df"][col].max())
            if hi <= lo:
                hi = lo + 1.0
            val = float(ds["x_df"][col].median())
            inputs.append(gr.Slider(minimum=lo, maximum=hi, value=val, label=col))
    return inputs


def predict(*values):
    model = _model()
    ds = _dataset()
    if model is None or ds is None:
        return "No model available. Run `python scripts/fetch_data.py` then `python scripts/train.py`."
    columns = ds["x_df"].columns
    row = pd.DataFrame([list(values)], columns=columns)
    for col, codes in ds["encoders"].items():
        uniques = pd.factorize(ds["x_df"][col].astype(str))[1]
        lookup = {str(u): i for i, u in enumerate(uniques)}
        row[col] = row[col].map(lambda v: lookup.get(str(v), 0))
    proba = model.predict_proba(row)
    idx = int(np.argmax(proba[0]))
    label = ds["y_uniques"][idx]
    confidence = float(proba[0][idx])
    return f"Prediction: {label}  (confidence {confidence:.2%})"


title = "Campus Recruitment Analysis"
description = "Production Gradio app for the Campus Recruitment Analysis ML model. Prediction runs against a local baseline or the exported model found in this project."
demo = gr.Interface(
    fn=predict,
    inputs=_inputs(),
    outputs=gr.Textbox(label="Prediction"),
    title=title,
    description=description,
)

if __name__ == "__main__":
    demo.launch()
