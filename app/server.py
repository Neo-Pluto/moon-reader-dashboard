"""WSGI application: routing, static files, multipart parsing, JSON responses."""
from __future__ import annotations

import base64
import json
import mimetypes
import os
import re
import traceback
from dataclasses import dataclass, field
from socketserver import ThreadingMixIn
from urllib.parse import parse_qs, unquote
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

from . import api, config, db, http

STATIC_DIR = os.path.join(config.BASE_DIR, "static")


@dataclass
class Ctx:
    environ: dict
    method: str
    path: str
    query: dict = field(default_factory=dict)
    body: bytes = b""
    _json: dict | None = None
    _form: dict | None = None
    _files: dict | None = None
    conn: object = None

    @property
    def json(self) -> dict:
        if self._json is None:
            raw = self.body or b"{}"
            try:
                self._json = json.loads(raw.decode("utf-8"))
            except Exception:
                self._json = {}
        return self._json

    def form(self) -> dict:
        if self._form is None:
            self._parse_multipart()
        return self._form or {}

    def files(self) -> dict:
        if self._files is None:
            self._parse_multipart()
        return self._files or {}

    def _parse_multipart(self) -> None:
        self._form, self._files = {}, {}
        ctype = self.environ.get("CONTENT_TYPE", "")
        if "multipart/form-data" not in ctype:
            return
        m = re.search(r'boundary="?([^";]+)"?', ctype)
        if not m:
            return
        boundary = b"--" + m.group(1).encode("ascii", "ignore")
        for chunk in self.body.split(boundary):
            if not chunk:
                continue
            chunk = chunk.lstrip(b"\r\n")
            if not chunk or chunk.startswith(b"--"):
                continue
            head, sep, data = chunk.partition(b"\r\n\r\n")
            if not sep:
                continue
            data = data.rstrip(b"\r\n")
            headers = head.decode("utf-8", "replace")
            name_m = re.search(r'name="([^"]*)"', headers)
            file_m = re.search(r'filename="([^"]*)"', headers)
            if not name_m:
                continue
            name = name_m.group(1)
            if file_m is not None:
                self._files[name] = {"filename": file_m.group(1), "data": data}
            else:
                self._form[name] = data.decode("utf-8", "replace")


def dispatch(ctx: Ctx) -> http.Response:
    for method, pattern, handler in http.ROUTES:
        if method != ctx.method:
            continue
        m = pattern.match(ctx.path)
        if not m:
            continue
        try:
            result = handler(ctx, **m.groupdict())
        except ValueError as exc:
            return http.json_response({"error": str(exc)}, 400)
        if isinstance(result, http.Response):
            return result
        return http.json_response(result)
    return http.json_response({"error": f"未知接口 {ctx.method} {ctx.path}"}, 404)


def _check_auth(environ) -> http.Response | None:
    if not config.APP_PASSWORD:
        return None
    header = environ.get("HTTP_AUTHORIZATION", "")
    if header.startswith("Basic "):
        try:
            given = base64.b64decode(header[6:]).decode("utf-8").partition(":")[2]
        except Exception:
            given = ""
        if given == config.APP_PASSWORD:
            return None
    return http.Response("需要登录", 401, "text/plain; charset=utf-8",
                         [("WWW-Authenticate", 'Basic realm="Moon Reader Hub"')])


def _static_file(rel: str) -> http.Response | None:
    rel = unquote(rel).lstrip("/")
    root = os.path.normpath(STATIC_DIR)
    target = os.path.normpath(os.path.join(root, rel))
    if not target.startswith(root + os.sep) or not os.path.isfile(target):
        return None
    ctype = mimetypes.guess_type(target)[0] or "application/octet-stream"
    if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
        ctype += "; charset=utf-8"
    with open(target, "rb") as fh:
        return http.Response(fh.read(), 200, ctype, [("Cache-Control", "no-cache")])


def _cover_file(name: str) -> http.Response | None:
    target = os.path.join(config.COVERS_DIR, os.path.basename(unquote(name)))
    if not os.path.isfile(target):
        return None
    ctype = mimetypes.guess_type(target)[0] or "image/jpeg"
    with open(target, "rb") as fh:
        return http.Response(fh.read(), 200, ctype, [("Cache-Control", "max-age=86400")])


def app(environ, start_response):
    method = environ.get("REQUEST_METHOD", "GET").upper()
    path = environ.get("PATH_INFO", "/") or "/"
    try:
        auth = _check_auth(environ)
        if auth is not None:
            return _send(start_response, auth)

        if path in ("/", "/index.html"):
            index = os.path.join(STATIC_DIR, "index.html")
            if os.path.isfile(index):
                with open(index, "rb") as fh:
                    return _send(start_response, http.Response(fh.read(), 200, "text/html; charset=utf-8"))
            return _send(start_response, http.Response("前端未安装", 404, "text/plain; charset=utf-8"))

        if path.startswith("/static/"):
            return _send(start_response, _static_file(path[len("/static/"):]) or
                         http.Response("not found", 404, "text/plain"))

        if path.startswith("/covers/"):
            return _send(start_response, _cover_file(path[len("/covers/"):]) or
                         http.Response("not found", 404, "text/plain"))

        if path == "/favicon.ico":
            return _send(start_response, http.Response(b"", 204, "image/x-icon"))

        if not path.startswith("/api/"):
            return _send(start_response, http.Response("not found", 404, "text/plain; charset=utf-8"))

        length = int(environ.get("CONTENT_LENGTH") or 0)
        body = environ["wsgi.input"].read(length) if length else b""
        query = {k: v[-1] for k, v in parse_qs(environ.get("QUERY_STRING", "")).items()}

        conn = config.connect()
        try:
            ctx = Ctx(environ=environ, method=method, path=path, query=query, body=body, conn=conn)
            resp = dispatch(ctx)
        finally:
            try:
                conn.close()
            except Exception:
                pass
        return _send(start_response, resp)
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        return _send(start_response, http.json_response({"error": "服务器内部错误"}, 500))


def _send(start_response, resp: http.Response):
    headers = [("Content-Type", resp.content_type), ("Content-Length", str(len(resp.body)))] + resp.headers
    start_response(f"{resp.status} {_reason(resp.status)}", headers)
    return [resp.body]


def _reason(status: int) -> str:
    return {
        200: "OK", 204: "No Content", 400: "Bad Request", 401: "Unauthorized",
        404: "Not Found", 405: "Method Not Allowed", 500: "Internal Server Error",
    }.get(status, "OK")


class ThreadingWSGIServer(ThreadingMixIn, WSGIServer):
    daemon_threads = True


class QuietHandler(WSGIRequestHandler):
    def log_message(self, fmt, *args):  # noqa: A003
        pass


def serve() -> None:
    config.ensure_dirs()
    conn = config.connect()
    db.init(conn)
    conn.close()
    httpd = make_server(config.HOST, config.PORT, app,
                        server_class=ThreadingWSGIServer, handler_class=QuietHandler)
    print(f"Moon Reader Hub {config.VERSION} on http://{config.HOST}:{config.PORT}", flush=True)
    httpd.serve_forever()
