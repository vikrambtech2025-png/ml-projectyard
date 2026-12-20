"""Serves the AR Chess web app and opens it in the browser.

Usage:  python server.py [--port 8000] [--open]
"""

import argparse
import http.server
import os
import socketserver
import webbrowser
import threading

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
MODELS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "models")


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=ROOT, **kwargs)

    def translate_path(self, path):
        parts = [p for p in path.split("?")[0].split("#")[0].split("/") if p]
        if parts and parts[0] == "models":
            return os.path.join(MODELS, *parts[1:])
        return super().translate_path(path)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, fmt, *args):
        pass


def main():
    parser = argparse.ArgumentParser(description="Serve the AR Chess web app.")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--no-open", action="store_true", help="do not open the browser")
    args = parser.parse_args()

    class Server(socketserver.ThreadingTCPServer):
        allow_reuse_address = True
        daemon_threads = True

    with Server(("0.0.0.0", args.port), Handler) as httpd:
        url = f"http://localhost:{args.port}"
        print("AR Chess web app running at", url)
        if not args.no_open:
            threading.Timer(0.6, lambda: webbrowser.open(url)).start()
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nStopped.")


if __name__ == "__main__":
    main()
