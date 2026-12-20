import os
import sys

import gradio as gr
import numpy as np

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(BASE, "src"))

from config import MODEL_DIR  # noqa: E402
from model_registry import load_model  # noqa: E402

IMG_SIZE = int(os.environ.get("IMG_SIZE", "128"))
CLASS_NAMES = [c for c in os.environ.get("CLASS_NAMES", "").split(",") if c]


def _load_image(path):
    from PIL import Image
    img = Image.open(path).convert("RGB")
    img = img.resize((IMG_SIZE, IMG_SIZE))
    return np.asarray(img, dtype=np.float32) / 255.0


def predict_image(path):
    model = load_model()
    if model is None:
        return "No model available. Place a saved model (.h5/.pt/.onnx/.joblib) in models/ or run scripts/train.py."
    arr = _load_image(path)
    if hasattr(model, "predict"):
        batch = np.expand_dims(arr, axis=0)
        try:
            out = np.asarray(model.predict(batch))
        except Exception:
            out = np.asarray(model.predict(batch.reshape(1, -1)))
    else:
        out = np.asarray(model.predict(arr.reshape(1, -1)))
    probs = out.ravel()
    idx = int(np.argmax(probs))
    if CLASS_NAMES:
        label = CLASS_NAMES[idx] if idx < len(CLASS_NAMES) else f"class_{idx}"
    else:
        label = f"class_{idx}"
    return f"Prediction: {label} (confidence {float(probs[idx]):.2%})"


title = "Classifying images of everyday objects using a neural network"
description = "Production Gradio app for the Classifying images of everyday objects using a neural network image classification model. Upload an image to get a prediction."
demo = gr.Interface(
    fn=predict_image,
    inputs=gr.Image(type="filepath", label="Upload image"),
    outputs=gr.Textbox(label="Prediction"),
    title=title,
    description=description,
)

if __name__ == "__main__":
    demo.launch()
