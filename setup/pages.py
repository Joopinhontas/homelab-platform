"""What the installation page and the dashboard share: sending files safely."""

import http.server
import json
import mimetypes
import os
import re
import socket

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
POLICY = (
    "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self';"
    " img-src 'self' data:; connect-src 'self'; base-uri 'none';"
    " form-action 'none'; frame-ancestors 'none'"
)


class Handler(http.server.BaseHTTPRequestHandler):
    sys_version = ""
    protocol_version = "HTTP/1.1"
    timeout = 60

    def log_message(self, *args):
        """Silent: an address or a header may hold a secret."""

    def policy(self):
        return POLICY

    def reply(self, status, body=b"", kind="application/json", headers=()):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", self.policy())
        for name, value in headers:
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def page(self, name, status=200):
        if not re.fullmatch(r"[a-z0-9-]+\.(html|css|js|woff2|svg|webp)", name):
            return self.reply(404, {"error": "not found"})
        try:
            with open(os.path.join(WEB, name), "rb") as handle:
                body = handle.read()
        except FileNotFoundError:
            return self.reply(404, {"error": "not found"})
        kind = "image/webp" if name.endswith(".webp") else mimetypes.guess_type(name)[0] or "font/woff2"
        if kind.startswith("text/"):
            kind += "; charset=utf-8"
        return self.reply(status, body, kind)

    def json_body(self):
        """The JSON object that was sent, or None once an error has been sent."""
        length = self.headers.get("Content-Length") or "0"
        if not length.isdigit() or int(length) > 64000:
            self.close_connection = True
            self.reply(413, {"error": "too big"})
            return None
        body = self.rfile.read(int(length))
        if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
            self.reply(415, {"error": "json only"})
            return None
        try:
            data = json.loads(body or b"{}")
        except ValueError:
            data = None
        if not isinstance(data, dict):
            self.reply(400, {"error": "bad request"})
            return None
        return data


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    address_family = socket.AF_INET
