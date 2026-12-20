import os
import sys

import gradio as gr
import joblib
import pandas as pd

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(BASE, "src"))

from config import DATA_DIR, MODEL_DIR  # noqa: E402
from io_utils import read_csv_safe  # noqa: E402
from model_registry import load_model  # noqa: E402

CACHE = {}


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
    df = read_csv_safe(path).dropna().reset_index(drop=True)
    text_col = None
    label_col = df.columns[-1]
    for cand in ("text", "texts", "message", "content", "review", "tweet", "headline", "title", "sentence"):
        if cand in df.columns:
            text_col = cand
            break
    if text_col is None:
        text_col = df.columns[0]
    data = {"df": df, "text_col": text_col, "label_col": label_col}
    CACHE["ds"] = data
    return data


def _model():
    if "model" in CACHE:
        return CACHE["model"]
    model = load_model()
    if model is None:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import Pipeline
        ds = _dataset()
        if ds is None:
            return None
        texts = ds["df"][ds["text_col"]].astype(str)
        labels = ds["df"][ds["label_col"]].astype(str)
        model = Pipeline([
            ("tfidf", TfidfVectorizer(max_features=5000, stop_words="english")),
            ("clf", LogisticRegression(max_iter=1000)),
        ])
        model.fit(texts, labels)
        os.makedirs(MODEL_DIR, exist_ok=True)
        joblib.dump(model, os.path.join(MODEL_DIR, "baseline.joblib"))
    CACHE["model"] = model
    return model


def predict_text(text):
    model = _model()
    if model is None:
        return "No model available. Run `python scripts/fetch_data.py` then `python scripts/train.py`."
    if not text.strip():
        return "Please enter some text."
    try:
        probs = model.predict_proba([text])[0]
        idx = int(probs.argmax())
        return f"Prediction: {model.classes_[idx]} (confidence {float(probs[idx]):.2%})"
    except AttributeError:
        return f"Prediction: {model.predict([text])[0]}"


title = "Sentiment_Analysis"
description = "Production Gradio app for the Sentiment_Analysis NLP model. Enter text to get a classification."
demo = gr.Interface(
    fn=predict_text,
    inputs=gr.Textbox(lines=5, label="Enter text"),
    outputs=gr.Textbox(label="Prediction"),
    title=title,
    description=description,
)

if __name__ == "__main__":
    demo.launch()
