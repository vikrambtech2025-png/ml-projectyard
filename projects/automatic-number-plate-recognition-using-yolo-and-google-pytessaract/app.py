import os

import gradio as gr


def detect(path):
    try:
        from ultralytics import YOLO
    except Exception:
        return "YOLO (ultralytics) is not installed or no weights were found. Place a YOLO model (.pt) in models/."
    weights = os.environ.get("YOLO_WEIGHTS") or "yolov8n.pt"
    model = YOLO(weights)
    results = model.predict(source=path, verbose=False)
    return results[0].plot()


title = "Automatic Number Plate Recognition using YOLO and Google Pytessaract"
description = "Production Gradio app for the Automatic Number Plate Recognition using YOLO and Google Pytessaract object detection model. Upload an image to detect objects."
demo = gr.Interface(
    fn=detect,
    inputs=gr.Image(type="filepath", label="Upload image"),
    outputs=gr.Image(type="numpy", label="Detections"),
    title=title,
    description=description,
)

if __name__ == "__main__":
    demo.launch()
