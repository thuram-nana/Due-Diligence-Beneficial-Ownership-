# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""The local server: a standard WSGI application, and a small server to run it on this computer.

Who may talk to it. By default it listens on 127.0.0.1 only. The link printed at start carries
a random key, which is exchanged for a cookie that other sites cannot send (HttpOnly, SameSite=
Strict). Every request must name an expected host, which stops DNS rebinding, and every change
must come from this app's own pages. The key proves who may use this copy of the app. It does
not prove who the reviewer is: that name is typed."""
from __future__ import annotations

import hmac
import mimetypes
import os
import secrets
import sys
import traceback
from http.cookies import CookieError, SimpleCookie
from socketserver import ThreadingMixIn
from urllib.parse import parse_qs, quote, unquote
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer

from .api import Api, Request
from .workspace import MAX_IMPORT

STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; connect-src 'self'; "
       "form-action 'none'; frame-ancestors 'none'; base-uri 'none'")
HEADERS = [("Content-Security-Policy", CSP), ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"),
           ("Cross-Origin-Opener-Policy", "same-origin"), ("Cross-Origin-Resource-Policy", "same-origin"),
           ("Permissions-Policy", "camera=(), microphone=(), geolocation=()"), ("Cache-Control", "no-store")]
_REASON = {200: "OK", 303: "See Other", 400: "Bad Request", 403: "Forbidden", 404: "Not Found", 405: "Method Not Allowed", 409: "Conflict",
           410: "Gone", 413: "Content Too Large", 422: "Unprocessable Content", 500: "Internal Server Error", 507: "Insufficient Storage"}


class App:
    """WSGI application. `hosts`: the host names (with port) it answers to."""

    def __init__(self, api: Api, key: str, hosts: set, cookie: str = "sdd"):
        self.api, self.key, self.hosts, self.cookie = api, key, {h.lower() for h in hosts}, cookie

    def __call__(self, env, start):
        try:
            status, headers, body = self.answer(env)
        except Exception:               # noqa: BLE001  (never show a trace to the browser)
            traceback.print_exc(file=sys.stderr)
            status, headers, body = 500, [("Content-Type", "application/json")], b'{"error":"internal","params":{}}'
        start(f"{status} {_REASON.get(status, 'Error')}", headers + HEADERS + [("Content-Length", str(len(body)))])
        return [] if env["REQUEST_METHOD"] == "HEAD" else [body]

    def answer(self, env):
        method, path = env["REQUEST_METHOD"], env.get("PATH_INFO", "/").encode("latin-1").decode("utf-8", "replace")
        if env.get("HTTP_HOST", "").lower() not in self.hosts:
            return self.refuse("host")
        query = {k: v[0] for k, v in parse_qs(env.get("QUERY_STRING", ""), keep_blank_values=True, max_num_fields=50).items()}
        if path == "/open" and method == "GET":
            if not hmac.compare_digest(query.get("key", "").encode(), self.key.encode()):
                return self.refuse("key")
            return 303, [("Location", "/"), ("Set-Cookie", f"{self.cookie}={self.key}; Path=/; HttpOnly; SameSite=Strict")], b""
        if not self.known(env):
            return self.refuse("key")
        if path.startswith("/api/"):
            return self.call(env, method, path, query)
        if method not in ("GET", "HEAD"):
            return 405, [], b""
        return self.static(path)

    def known(self, env) -> bool:
        try:
            c = SimpleCookie(env.get("HTTP_COOKIE", "")).get(self.cookie)
        except CookieError:
            return False
        return bool(c) and hmac.compare_digest(c.value.encode(), self.key.encode())

    def call(self, env, method, path, query):
        if method not in ("GET", "HEAD"):
            origin = env.get("HTTP_ORIGIN")
            if env.get("HTTP_X_SDD") != "1" or (origin and origin.split("://", 1)[-1].lower() not in self.hosts):
                return self.refuse("origin")
        try:
            size = int(env.get("CONTENT_LENGTH") or 0)
        except ValueError:
            size = -1
        limit = MAX_IMPORT if path == "/api/cases/bring-in" else 60_000_000
        if size < 0 or size > limit:
            return 413, [("Content-Type", "application/json")], b'{"error":"file_too_large","params":{"mb":%d}}' % (limit // 1_000_000)
        body = env["wsgi.input"].read(size) if size else b""
        r = self.api.handle(Request("GET" if method == "HEAD" else method, path, query, body, unquote(env.get("HTTP_X_REVIEWER", ""))))
        headers = [("Content-Type", r.type)]
        if r.file_name:
            plain = "".join(ch if ch.isascii() and (ch.isalnum() or ch in "-_. ") else "_" for ch in r.file_name)
            headers.append(("Content-Disposition", f"attachment; filename=\"{plain}\"; filename*=UTF-8''{quote(r.file_name)}"))
        return r.status, headers, r.body

    def static(self, path):
        name = "index.html" if path == "/" else path.lstrip("/")
        full = os.path.realpath(os.path.join(STATIC, name))
        if not full.startswith(os.path.realpath(STATIC) + os.sep) or not os.path.isfile(full):
            return 404, [("Content-Type", "text/plain; charset=utf-8")], b"Not found"
        with open(full, "rb") as fh:
            body = fh.read()
        kind = {".js": "text/javascript", ".css": "text/css", ".html": "text/html", ".woff2": "font/woff2", ".svg": "image/svg+xml"}.get(os.path.splitext(full)[1]) \
            or mimetypes.guess_type(full)[0] or "application/octet-stream"
        return 200, [("Content-Type", kind + ("; charset=utf-8" if kind.startswith("text/") else ""))], body

    def refuse(self, why):
        page = ("<!doctype html><meta charset=utf-8><title>SIGIL Due Diligence</title><p>Open the app with the link it printed when it started."
                "<p lang=fr>Ouvrez l'application avec le lien affiché à son démarrage.")
        return 403, [("Content-Type", "text/html; charset=utf-8"), ("X-Refused", why)], page.encode()


class _Server(ThreadingMixIn, WSGIServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"


class _Quiet(WSGIRequestHandler):
    server_version, sys_version = "SDD", ""
    timeout = 60

    def log_message(self, *args):       # addresses and file names stay out of the terminal
        pass


def serve(api: Api, port: int = 8714, host: str = "127.0.0.1", key: str | None = None):
    """Returns (server, link). Call server.serve_forever()."""
    key = key or secrets.token_urlsafe(24)
    httpd = None
    for p in ([port] if port == 0 else range(port, port + 20)):
        try:
            httpd = _Server((host, p), _Quiet)
            break
        except OSError:
            continue
    if httpd is None:
        raise SystemExit(f"No free port between {port} and {port + 19}.")
    real = httpd.server_address[1]
    hosts = {f"127.0.0.1:{real}", f"localhost:{real}"} | ({f"{host}:{real}"} if host not in ("0.0.0.0", "") else set())
    httpd.set_app(App(api, key, hosts, f"sdd{real}"))
    return httpd, f"http://127.0.0.1:{real}/open?key={key}"
