"""Chuyển tiếp tới search. `POST /order {"reversed": true}` thì đảo thứ tự kết quả, để đo thiên lệch vị trí."""

import json
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

UPSTREAM = "http://search:8000"
state = {"reversed": False}


class Handler(BaseHTTPRequestHandler):
    def _reply(self, status: int, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        try:
            with urllib.request.urlopen(UPSTREAM + self.path, timeout=10) as r:
                status, body = r.status, r.read()
        except urllib.error.HTTPError as exc:
            status, body = exc.code, exc.read()
        except OSError:
            status, body = 502, b'{"code":"SEARCH_DOWN"}'
        if status == 200 and state["reversed"] and self.path.startswith("/v1/search"):
            data = json.loads(body)
            data["items"].reverse()
            body = json.dumps(data).encode()
        self._reply(status, body)

    def do_POST(self):
        state["reversed"] = bool(json.loads(self.rfile.read(int(self.headers["Content-Length"])))["reversed"])
        self._reply(200, json.dumps(state).encode())

    def log_message(self, *_):
        pass


ThreadingHTTPServer(("", 8000), Handler).serve_forever()
