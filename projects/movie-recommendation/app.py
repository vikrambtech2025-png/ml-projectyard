import os
import sys

import gradio as gr
import pandas as pd

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(BASE, "src"))

from config import DATA_DIR  # noqa: E402

CACHE = {}


def _dataset():
    if "ds" in CACHE:
        return CACHE["ds"]
    if not os.path.isdir(DATA_DIR):
        return None
    csvs = [f for f in sorted(os.listdir(DATA_DIR)) if f.endswith(".csv")]
    if not csvs:
        return None
    df = pd.read_csv(os.path.join(DATA_DIR, csvs[0]))
    CACHE["ds"] = df
    return df


def _item_column(df):
    for cand in ("title", "name", "movie", "book", "item", "product"):
        if cand in df.columns:
            return cand
    return df.columns[-1]


def recommend(item):
    df = _dataset()
    if df is None:
        return "No dataset found. Run `python scripts/fetch_data.py` first."
    col = _item_column(df)
    counts = df[col].value_counts()
    top = [str(x) for x in counts.head(10).index if str(x) != item]
    return "Recommended:\n" + "\n".join(f"- {x}" for x in top)


title = "Movie Recommendation"
description = "Production Gradio app for the Movie Recommendation recommendation model."
demo = gr.Interface(
    fn=recommend,
    inputs=gr.Dropdown(choices=[] if _dataset() is None else sorted(_dataset()[_item_column(_dataset())].astype(str).unique().tolist()), label="Choose an item"),
    outputs=gr.Textbox(lines=12, label="Recommendations"),
    title=title,
    description=description,
)

if __name__ == "__main__":
    demo.launch()
