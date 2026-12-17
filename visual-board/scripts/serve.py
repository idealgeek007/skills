#!/usr/bin/env python3
"""Serve a visual board on 127.0.0.1. Usage: serve.py BOARD_DIR [--port N]
GET /             viewer
GET /api/board    full board JSON
GET /api/rev      {"rev": N}
POST /api/op      one human operation (add_comment, update_comment, move, set_status, resolve)
GET /assets/...   board images
Writes BOARD_DIR/server.json with {pid, port}; removes it on exit."""
import argparse
import atexit
import json
import os
import signal
import socket
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import boardlib as bl  # noqa: E402

VIEWER = os.path.join(os.path.dirname(HERE), "viewer", "index.html")


def free_port(preferred):
    for port in [preferred] + list(range(preferred + 1, preferred + 50)):
        with socket.socket() as s:
            # Same option the HTTP server uses, so a port in TIME_WAIT from a recent restart is reused.
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def make_handler(board_dir, port):
    allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    allowed_origins = {f"http://{h}" for h in allowed_hosts}
    assets_root = os.path.realpath(os.path.join(board_dir, bl.ASSETS))

    class H(BaseHTTPRequestHandler):
        def log_message(self, fmt, *a):
            pass

        def _send(self, code, body, ctype="application/json"):
            if isinstance(body, (dict, list)):
                body = json.dumps(body, ensure_ascii=False).encode()
            elif isinstance(body, str):
                body = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                             "img-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
            self.end_headers()
            self.wfile.write(body)

        def _trusted(self):
            """DNS-rebinding / CSRF guard: Host must be our loopback address, and Origin
            (when the browser sends one) must be too."""
            if self.headers.get("Host", "") not in allowed_hosts:
                return False
            origin = self.headers.get("Origin")
            return origin is None or origin in allowed_origins

        def do_GET(self):
            if not self._trusted():
                return self._send(403, {"error": "untrusted host"})
            path = self.path.split("?", 1)[0]
            if path in ("/", "/index.html"):
                with open(VIEWER, "rb") as f:
                    return self._send(200, f.read(), "text/html; charset=utf-8")
            if path == "/api/board":
                return self._send(200, bl.load(board_dir))
            if path == "/api/rev":
                return self._send(200, {"rev": bl.load(board_dir)["rev"]})
            if path.startswith("/assets/"):
                from urllib.parse import unquote
                full = os.path.realpath(os.path.join(board_dir, unquote(path.lstrip("/"))))
                if not full.startswith(assets_root + os.sep) or not os.path.isfile(full):
                    return self._send(404, {"error": "not found"})
                ctype = bl.IMAGE_TYPES.get(os.path.splitext(full)[1].lower())
                if not ctype:  # only raster images are ever served from assets/
                    return self._send(404, {"error": "not found"})
                with open(full, "rb") as f:
                    data = f.read()
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "max-age=3600")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Content-Security-Policy", "default-src 'none'; sandbox")
                self.end_headers()
                self.wfile.write(data)
                return
            self._send(404, {"error": "not found"})

        def do_POST(self):
            if self.path != "/api/op":
                return self._send(404, {"error": "not found"})
            if not self._trusted():
                return self._send(403, {"error": "untrusted host or origin"})
            if not self.headers.get("Content-Type", "").startswith("application/json"):
                return self._send(415, {"error": "application/json required"})
            try:
                n = int(self.headers.get("Content-Length", "0"))
                op = json.loads(self.rfile.read(n) or b"{}")
                result = bl.apply_op(board_dir, op, "human")
                self._send(200, result)
            except (ValueError, KeyError, TypeError, OSError) as e:
                self._send(400, {"error": str(e)})

    return H


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("board_dir")
    ap.add_argument("--port", type=int, default=4777)
    a = ap.parse_args()
    board_dir = os.path.abspath(a.board_dir)
    if not os.path.isfile(os.path.join(board_dir, bl.BOARD_FILE)):
        sys.exit(f"no board.json in {board_dir}")
    port = free_port(a.port)
    srv = ThreadingHTTPServer(("127.0.0.1", port), make_handler(board_dir, port))
    info_path = os.path.join(board_dir, "server.json")
    with open(info_path, "w") as f:
        json.dump({"pid": os.getpid(), "port": port}, f)

    def cleanup(*_):
        try:
            os.remove(info_path)
        except OSError:
            pass
        os._exit(0)

    atexit.register(cleanup)
    signal.signal(signal.SIGTERM, cleanup)
    print(f"serving {board_dir} on http://127.0.0.1:{port}/", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
