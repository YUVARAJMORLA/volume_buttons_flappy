"""Lightweight HTTP server for containerized deployment (Render / Docker)."""

from __future__ import annotations

import json
import os
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PUBLIC_DIR = Path(__file__).resolve().parent / "public"


class GameHTTPHandler(SimpleHTTPRequestHandler):
    """Serves static files from public/ and a /health endpoint for Render/Vercel."""

    def __init__(self, *args: object, **kwargs: object) -> None:
        kwargs.setdefault("directory", str(PUBLIC_DIR))
        super().__init__(*args, **kwargs)

    def do_GET(self) -> None:
        if self.path == "/health":
            body = json.dumps({"status": "ok"}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if self.path in ("", "/"):
            self.path = "/index.html"
        super().do_GET()

    def log_message(self, format: str, *args: object) -> None:
        # Keep container logs concise
        pass


# Top-level WSGI entrypoint for Vercel's Python runtime
def app(environ: dict, start_response: object) -> list[bytes]:
    path = environ.get("PATH_INFO", "/")
    if path == "/health":
        body = json.dumps({"status": "ok"}).encode("utf-8")
        start_response(
            "200 OK",
            [("Content-Type", "application/json"), ("Content-Length", str(len(body)))],
        )
        return [body]

    body = (PUBLIC_DIR / "index.html").read_bytes()
    start_response(
        "200 OK",
        [("Content-Type", "text/html; charset=utf-8"), ("Content-Length", str(len(body)))],
    )
    return [body]


# Top-level handler for BaseHTTPRequestHandler-compatible runners
handler = GameHTTPHandler


def main() -> None:
    port = int(os.environ.get("PORT", "10000"))
    server = ThreadingHTTPServer(("0.0.0.0", port), GameHTTPHandler)
    print(f"Flappy Earphone web server listening on 0.0.0.0:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
