"""Launcher script to start both Streamlit and Gradio servers."""

import os
import sys
import subprocess
import time
import signal
import atexit

ROOT = os.path.dirname(os.path.abspath(__file__))


def run_training_if_needed():
    """Train models if they don't exist yet."""
    models_exist = all([
        os.path.exists(os.path.join(ROOT, "models", "reserve", "rf_model.pkl")),
        os.path.exists(os.path.join(ROOT, "models", "production", "production_forecaster.pkl")),
        os.path.exists(os.path.join(ROOT, "models", "shortfall", "shortfall_classifier.pkl")),
    ])
    if not models_exist:
        print("Models not found. Training pipeline...")
        subprocess.run([sys.executable, "-m", "src.train_pipeline"], cwd=ROOT)


def main():
    run_training_if_needed()

    # Launch Gradio
    print("Starting Gradio app on http://localhost:7860 ...")
    gradio_proc = subprocess.Popen(
        [sys.executable, "gradio_app/app.py"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )

    time.sleep(8)

    # Launch Streamlit
    print("Starting Streamlit app on http://localhost:8501 ...")
    streamlit_proc = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", "streamlit_app/app.py",
         "--server.port", "8501", "--server.headless", "true"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )

    def cleanup():
        print("\nShutting down servers...")
        for p in (gradio_proc, streamlit_proc):
            if p and p.poll() is None:
                p.terminate()
        time.sleep(2)

    atexit.register(cleanup)

    print("\n" + "=" * 50)
    print("MOIL Manganese AI Platform is running:")
    print("  Streamlit Dashboard: http://localhost:8501")
    print("  Gradio Playground:   http://localhost:7860")
    print("  Press Ctrl+C to stop.")
    print("=" * 50)

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        cleanup()


if __name__ == "__main__":
    main()
