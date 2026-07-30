"""
Local server for the job application tracker dashboard, with a live-editable
status dropdown (persists to tracker/applications.csv immediately on change).

Usage:
    python dashboard_server.py [--port 8787]
Then open http://localhost:8787 in a browser. Leave this running in a
terminal; Ctrl+C to stop. For a read-only static file (no server needed),
use dashboard.py instead.
"""
from __future__ import annotations

import argparse
import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

import dashboard
import track_application as ta

OUTPUT_DIR = dashboard.ROOT / "output"


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            rows = dashboard.read_rows()
            body = dashboard.build_html(rows, editable=True).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif path.startswith("/output/"):
            self._serve_output_file(path[len("/output/"):])
        else:
            self.send_response(404)
            self.end_headers()

    def _serve_output_file(self, rel_path: str) -> None:
        rel_path = unquote(rel_path)
        candidate = (OUTPUT_DIR / rel_path).resolve()
        if OUTPUT_DIR.resolve() not in candidate.parents or not candidate.is_file():
            self.send_response(404)
            self.end_headers()
            return
        content_type = mimetypes.guess_type(str(candidate))[0] or "application/octet-stream"
        data = candidate.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        if path != "/update-status":
            self.send_response(404)
            self.end_headers()
            return

        length = int(self.headers.get("Content-Length", 0))
        try:
            payload = json.loads(self.rfile.read(length))
            company, role, status = payload["company"], payload["role"], payload["status"]
        except (KeyError, json.JSONDecodeError):
            self.send_response(400)
            self.end_headers()
            return

        n = ta.update_status(company, role, status=status)
        if n == 0:
            self.send_response(404)
            self.end_headers()
            return

        body = json.dumps({"ok": True}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):  # quieter console output
        pass


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument("--host", default="127.0.0.1")
    args = parser.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), Handler)
    server.daemon_threads = True
    print(f"Dashboard running at http://{args.host}:{args.port} (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
