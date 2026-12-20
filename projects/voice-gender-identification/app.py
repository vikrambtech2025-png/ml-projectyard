import os

import gradio as gr


def transcribe(path):
    if not path:
        return "Upload an audio file."
    try:
        import whisper
    except Exception:
        return f"Audio received: {os.path.basename(path)}. Install `openai-whisper` to enable transcription."
    model = whisper.load_model(os.environ.get("WHISPER_MODEL", "base"))
    result = model.transcribe(path)
    return result["text"]


title = "Voice-Gender_identification"
description = "Production Gradio app for the Voice-Gender_identification speech model. Upload audio to transcribe."
demo = gr.Interface(
    fn=transcribe,
    inputs=gr.Audio(type="filepath", label="Upload audio"),
    outputs=gr.Textbox(lines=5, label="Transcript"),
    title=title,
    description=description,
)

if __name__ == "__main__":
    demo.launch()
