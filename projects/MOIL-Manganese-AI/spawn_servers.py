"""Spawn Streamlit + Gradio as detached background servers (non-blocking)."""

import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
PID_FILE = os.path.join(ROOT, ".server_pids")


def spawn(name, args, logfile):
    log_path = os.path.join(ROOT, f"{logfile}.log")
    with open(log_path, "w", encoding="utf-8") as f:
        proc = subprocess.Popen(
            args,
            cwd=ROOT,
            stdout=f,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
            close_fds=True,
        )
    print(f"[{name}] pid={proc.pid}, log={log_path}")
    return proc.pid


def main():
    pids = {}
    pids["streamlit"] = spawn("streamlit", [
        sys.executable, "-m", "streamlit", "run",
        "streamlit_app/app.py", "--server.headless", "true",
        "--server.port", "8501",
    ], "s_out")
    pids["gradio"] = spawn("gradio", [
        sys.executable, "gradio_app/app.py",
    ], "g_out")

    with open(PID_FILE, "w") as f:
        for name, pid in pids.items():
            f.write(f"{name}={pid}\n")
    print(f"PIDs written to {PID_FILE}")


if __name__ == "__main__":
    main()