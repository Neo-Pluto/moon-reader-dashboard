"""A tiny WebDAV server (PROPFIND + GET) used to test the sync pipeline."""
from __future__ import annotations

import base64
import os
import sys
import urllib.parse
from email.utils import formatdate
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
FILES_DIR = os.environ.get("FAKE_WEBDAV_DIR", os.path.join(ROOT, "..", "data", "dev", "backups"))
USER = os.environ.get("FAKE_WEBDAV_USER", "wm")
PASSWORD = os.environ.get("FAKE_WEBDAV_PASS", "secret")
PREFIX = "/dav"
PORT = int(os.environ.get("FAKE_WEBDAV_PORT", "8101"))


def _xml_escape(text: str) -> str:
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


class Handler(BaseHTTPRequestHandler):
    server_version = "FakeWebDAV/1.0"

    def log_message(self, fmt, *args):  # noqa: A003
        pass

    def _authorized(self) -> bool:
        header = self.headers.get("Authorization", "")
        if not header.startswith("Basic "):
            return False
        try:
            user, _, pw = base64.b64decode(header[6:]).decode().partition(":")
        except Exception:
            return False
        return user == USER and pw == PASSWORD

    def _deny(self):
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="dav"')
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_PROPFIND(self):  # noqa: N802
        if not self._authorized():
            return self._deny()
        path = urllib.parse.unquote(urllib.parse.urlparse(self.path).path)
        if path.rstrip("/") != PREFIX:
            self.send_response(404)
            self.end_headers()
            return
        entries = [
            f'<d:response><d:href>{PREFIX}/</d:href><d:propstat><d:prop>'
            f"<d:resourcetype><d:collection/></d:resourcetype>"
            f"</d:prop><d:status>HTTP/1.1 200 OK</d:status></d:propstat></d:response>"
        ]
        for name in sorted(os.listdir(FILES_DIR)):
            if not name.lower().endswith(".mrpro"):
                continue
            full = os.path.join(FILES_DIR, name)
            entries.append(
                "<d:response><d:href>"
                + _xml_escape(f"{PREFIX}/" + urllib.parse.quote(name))
                + "</d:href><d:propstat><d:prop>"
                + f"<d:getcontentlength>{os.path.getsize(full)}</d:getcontentlength>"
                + f"<d:getlastmodified>{formatdate(os.path.getmtime(full), usegmt=True)}</d:getlastmodified>"
                + "</d:prop><d:status>HTTP/1.1 200 OK</d:status></d:propstat></d:response>"
            )
        body = (
            '<?xml version="1.0" encoding="utf-8"?>'
            '<d:multistatus xmlns:d="DAV:">' + "".join(entries) + "</d:multistatus>"
        ).encode("utf-8")
        self.send_response(207)
        self.send_header("Content-Type", 'application/xml; charset="utf-8"')
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        if not self._authorized():
            return self._deny()
        path = urllib.parse.unquote(urllib.parse.urlparse(self.path).path)
        if not path.startswith(PREFIX + "/"):
            self.send_response(404)
            self.end_headers()
            return
        name = os.path.basename(path)
        full = os.path.join(FILES_DIR, name)
        if not os.path.isfile(full):
            self.send_response(404)
            self.end_headers()
            return
        with open(full, "rb") as fh:
            body = fh.read()
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    os.makedirs(FILES_DIR, exist_ok=True)
    httpd = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"fake webdav on http://127.0.0.1:{PORT}{PREFIX}/ serving {FILES_DIR}", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        sys.exit(0)
